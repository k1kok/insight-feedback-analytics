import time

PROCESSO_INICIO = time.perf_counter()

import os
import re
import json
import hashlib
import hmac
import inspect
import secrets
import socket
import threading
import uuid
import unicodedata
import urllib.error
import urllib.request
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv
import httpx
from fastapi import BackgroundTasks, Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from supabase import create_client

try:
    from supabase import ClientOptions
except ImportError:  # Compatibilidade com supabase-py 1.x usado localmente.
    from supabase.lib.client_options import ClientOptions

from services.email_service import (
    EmailInvalidoError,
    EmailServiceError,
    SMTPAuthError,
    SMTPConfigError,
    enviar_codigo_confirmacao,
)
from services.gemini_service import (
    GeminiAudioError,
    analisar_audio_feedback_ia,
    analisar_feedback_ia,
    obter_gemini_model,
)


BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"
load_dotenv(dotenv_path=ENV_PATH, override=False)

app = FastAPI(title="InSight API")
security = HTTPBearer(auto_error=False)

ORIGENS_LOCAIS = [
    "http://127.0.0.1:5500",
    "http://localhost:5500",
]
ORIGENS_CONFIGURADAS = [
    *os.getenv("FRONTEND_URL", "").split(","),
    *os.getenv("CORS_ALLOW_ORIGINS", "").split(","),
]
CORS_ALLOW_ORIGINS = list(dict.fromkeys(
    origem_limpa
    for origem in [*ORIGENS_LOCAIS, *ORIGENS_CONFIGURADAS]
    if (
        (origem_limpa := origem.strip().rstrip("/"))
        and origem_limpa != "*"
        and origem_limpa.startswith(("http://", "https://"))
    )
))

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ALLOW_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

WHATSAPP_VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN", "")
WHATSAPP_ACCESS_TOKEN = (
    os.getenv("WHATSAPP_ACCESS_TOKEN")
    or os.getenv("META_ACCESS_TOKEN")
    or os.getenv("WHATSAPP_TOKEN")
    or ""
).strip()
WHATSAPP_PHONE_NUMBER_ID = (
    os.getenv("WHATSAPP_PHONE_NUMBER_ID")
    or os.getenv("WHATSAPP_PHONE_ID")
    or ""
).strip()
WHATSAPP_BUSINESS_ACCOUNT_ID = os.getenv("WHATSAPP_BUSINESS_ACCOUNT_ID", "").strip()
WHATSAPP_API_VERSION = (
    os.getenv("WHATSAPP_API_VERSION")
    or os.getenv("META_GRAPH_API_VERSION")
    or "v25.0"
).strip() or "v25.0"
WHATSAPP_SEND_MODE = os.getenv("WHATSAPP_SEND_MODE", "mock").strip().lower()
WHATSAPP_SEND_ENABLED = os.getenv("WHATSAPP_SEND_ENABLED", "false").strip().lower() == "true"
WHATSAPP_SEND_RESPONSES = os.getenv("WHATSAPP_SEND_RESPONSES", "false").strip().lower() == "true"
WHATSAPP_AUTO_REPLY = os.getenv("WHATSAPP_AUTO_REPLY", "true").strip().lower() == "true"
WHATSAPP_VERIFY_SIGNATURE = os.getenv("WHATSAPP_VERIFY_SIGNATURE", "false").strip().lower() == "true"
META_APP_SECRET = os.getenv("META_APP_SECRET", "")
ENABLE_AUDIO_ANALYSIS = os.getenv("ENABLE_AUDIO_ANALYSIS", "true").strip().lower() == "true"
ENABLE_DEBUG_ROUTES = os.getenv("ENABLE_DEBUG_ROUTES", "false").strip().lower() == "true"
MAX_WHATSAPP_AUDIO_MB = float(os.getenv("MAX_WHATSAPP_AUDIO_MB", "16") or "16")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = obter_gemini_model()
GEMINI_ENABLED = os.getenv("GEMINI_ENABLED", "true").strip().lower() == "true"
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY") or os.getenv("SUPABASE_KEY")
SUPABASE_DB_KEY = SUPABASE_SERVICE_ROLE_KEY
EMPRESA_ID_DEFAULT = os.getenv("EMPRESA_ID_DEFAULT") or None
CADASTRO_CODIGO_MINUTOS = max(5, int(os.getenv("CADASTRO_CODIGO_MINUTOS", "15")))
CADASTRO_REENVIO_INTERVALO_SEGUNDOS = max(
    30,
    int(os.getenv("CADASTRO_REENVIO_INTERVALO_SEGUNDOS", "60")),
)
CADASTRO_REENVIO_LIMITE = max(2, int(os.getenv("CADASTRO_REENVIO_LIMITE", "5")))
CADASTRO_REENVIO_JANELA_MINUTOS = max(
    15,
    int(os.getenv("CADASTRO_REENVIO_JANELA_MINUTOS", "60")),
)
SUPABASE_TIMEOUT_SEGUNDOS = min(
    30.0,
    max(3.0, float(os.getenv("SUPABASE_TIMEOUT_SEGUNDOS", "10"))),
)
CADASTRO_CODIGO_SECRET = (
    os.getenv("CADASTRO_CODIGO_SECRET")
    or os.getenv("JWT_SECRET")
    or ""
)
FRONTEND_PUBLIC_URL = next(
    (
        origem.strip().rstrip("/")
        for origem in os.getenv("FRONTEND_URL", "").split(",")
        if origem.strip().startswith(("http://", "https://"))
    ),
    "http://127.0.0.1:5500",
)
RECUPERACAO_SENHA_REDIRECT_URL = (
    f"{FRONTEND_PUBLIC_URL}/redefinir-senha.html"
)
MENSAGEM_RECUPERACAO_NEUTRA = (
    "Se o e-mail estiver cadastrado, você receberá as instruções para redefinir sua senha."
)

WHATSAPP_FEEDBACK_NAMESPACE = uuid.UUID("2c934a19-e81a-4b26-a2a9-dfd9617fe5f8")
WHATSAPP_AUDIO_MIME_PREFIXES = ("audio/",)
WHATSAPP_AUDIO_MIME_EXTRAS = {"application/ogg", "video/ogg"}
WHATSAPP_MESSAGE_IDS_EM_PROCESSAMENTO: dict[str, datetime] = {}
CADASTRO_LOCKS: dict[str, threading.Lock] = {}
CADASTRO_LOCKS_GUARD = threading.Lock()


def criar_opcoes_supabase():
    parametros = inspect.signature(ClientOptions).parameters
    opcoes = {
        "postgrest_client_timeout": SUPABASE_TIMEOUT_SEGUNDOS,
        "storage_client_timeout": int(SUPABASE_TIMEOUT_SEGUNDOS),
    }
    if "function_client_timeout" in parametros:
        opcoes["function_client_timeout"] = int(SUPABASE_TIMEOUT_SEGUNDOS)
    if "httpx_client" in parametros:
        opcoes["httpx_client"] = httpx.Client(timeout=SUPABASE_TIMEOUT_SEGUNDOS)
    return ClientOptions(**opcoes)

supabase = (
    create_client(SUPABASE_URL, SUPABASE_DB_KEY, options=criar_opcoes_supabase())
    if SUPABASE_URL and SUPABASE_DB_KEY
    else None
)
supabase_admin = (
    create_client(
        SUPABASE_URL,
        SUPABASE_SERVICE_ROLE_KEY,
        options=criar_opcoes_supabase(),
    )
    if SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY
    else None
)


def log_insight(mensagem: str) -> None:
    print(f"[InSight] {mensagem}", flush=True)


def duracao_ms(inicio: float) -> int:
    return max(0, round((time.perf_counter() - inicio) * 1000))


def mascarar_email(email: str | None) -> str:
    texto = normalizar_email(email) if email else ""
    if "@" not in texto:
        return "ausente"
    usuario, dominio = texto.split("@", 1)
    return f"{usuario[:1] or '*'}***@{dominio}"


def mascarar_telefone(telefone: str | None) -> str:
    digitos = re.sub(r"\D", "", str(telefone or ""))
    if not digitos:
        return "ausente"
    if len(digitos) <= 4:
        return "*" * len(digitos)
    return f"{digitos[:2]}***{digitos[-4:]}"


def mascarar_identificador(valor: str | None) -> str:
    texto = str(valor or "").strip()
    if not texto:
        return "ausente"
    if len(texto) <= 10:
        return "***"
    return f"{texto[:5]}...{texto[-4:]}"


def log_cadastro(etapa: str, inicio: float, *, resultado: str | None = None) -> None:
    sufixo = f" resultado={resultado}" if resultado else ""
    log_insight(
        f"cadastro_funcionario etapa={etapa} duracao_ms={duracao_ms(inicio)}{sufixo}"
    )


@contextmanager
def bloquear_cadastro(email: str):
    chave = normalizar_email(email)
    with CADASTRO_LOCKS_GUARD:
        lock = CADASTRO_LOCKS.setdefault(chave, threading.Lock())
    with lock:
        yield


def status_env(nome: str) -> str:
    return "configurado" if os.getenv(nome) else "ausente"


def exigir_rotas_debug() -> None:
    if not ENABLE_DEBUG_ROUTES:
        raise HTTPException(status_code=404, detail="Rota de diagnostico desativada.")


def mascarar_valor(valor: str | None) -> str:
    texto = str(valor or "")
    if not texto:
        return "ausente"
    if len(texto) <= 8:
        return "***configurado***"
    return f"{texto[:4]}...{texto[-4:]}"


@app.on_event("startup")
async def log_startup():
    rotas = sorted(
        rota.path
        for rota in app.routes
        if getattr(rota, "path", "").startswith(("/webhook", "/health", "/debug"))
    )
    log_insight(f"Backend iniciado. Porta configurada: {os.getenv('PORT', '8010')}.")
    log_insight(
        "inicializacao etapa=app_pronta "
        f"duracao_ms={duracao_ms(PROCESSO_INICIO)} "
        f"supabase_timeout_s={SUPABASE_TIMEOUT_SEGUNDOS:g}"
    )
    log_insight(
        "cadastro_env "
        f"SMTP_HOST={status_env('SMTP_HOST')} "
        f"SMTP_USER={status_env('SMTP_USER')} "
        f"SMTP_PASSWORD={status_env('SMTP_PASSWORD')} "
        f"SMTP_FROM={status_env('SMTP_FROM')} "
        f"SMTP_PORT={os.getenv('SMTP_PORT', '587')} "
        f"SMTP_TIMEOUT_SEGUNDOS={os.getenv('SMTP_TIMEOUT_SEGUNDOS', '10')} "
        f"EMAIL_TRANSPORT={os.getenv('EMAIL_TRANSPORT', 'auto')} "
        f"BREVO_API_KEY={status_env('BREVO_API_KEY')} "
        f"CADASTRO_CODIGO_SECRET={status_env('CADASTRO_CODIGO_SECRET')}"
    )
    log_insight("Modulo principal carregado.")
    log_insight("Configuracao local carregada quando backend/.env esta presente.")
    log_insight(f"Rotas de diagnostico/webhook registradas: {', '.join(rotas)}")
    log_insight(
        "WhatsApp env: "
        f"WHATSAPP_ACCESS_TOKEN={'configurado' if WHATSAPP_ACCESS_TOKEN else 'ausente'}, "
        f"WHATSAPP_PHONE_ID={status_env('WHATSAPP_PHONE_ID')}, "
        f"WHATSAPP_TOKEN={status_env('WHATSAPP_TOKEN')}, "
        f"WHATSAPP_BUSINESS_ACCOUNT_ID={status_env('WHATSAPP_BUSINESS_ACCOUNT_ID')}, "
        f"WHATSAPP_API_VERSION={WHATSAPP_API_VERSION}, "
        f"WHATSAPP_PHONE_NUMBER_ID={'configurado' if WHATSAPP_PHONE_NUMBER_ID else 'ausente'}, "
        f"WHATSAPP_VERIFY_TOKEN={status_env('WHATSAPP_VERIFY_TOKEN')}, "
        f"WHATSAPP_SEND_MODE={WHATSAPP_SEND_MODE}, "
        f"WHATSAPP_SEND_ENABLED={WHATSAPP_SEND_ENABLED}, "
        f"WHATSAPP_SEND_RESPONSES={WHATSAPP_SEND_RESPONSES}, "
        f"WHATSAPP_VERIFY_SIGNATURE={WHATSAPP_VERIFY_SIGNATURE}"
    )


class LoginPayload(BaseModel):
    email: str
    senha: str


class CadastroPayload(LoginPayload):
    nome: str
    cargo: str = "Funcionario"
    cnpj: str
    token: str


class ConfirmarCadastroPayload(CadastroPayload):
    codigo: str


class TesteEmailPayload(BaseModel):
    email: str


class RefreshPayload(BaseModel):
    refresh_token: str


class SolicitarRecuperacaoSenhaPayload(BaseModel):
    email: str


class RedefinirSenhaPayload(BaseModel):
    nova_senha: str
    confirmar_senha: str
    access_token: str | None = None
    refresh_token: str | None = None
    tipo: str | None = None


class EnviarWhatsAppPayload(BaseModel):
    telefone: str
    mensagem: str


class ProgramarWhatsAppPayload(BaseModel):
    telefone: str
    mensagem: str | None = None
    agendada_para: str
    template_nome: str | None = None
    template_linguagem: str | None = "pt_BR"
    template_parametros: dict | list | None = None
    tipo: str | None = "texto"


class TestarIaPayload(BaseModel):
    mensagem: str


class SimularConversaPayload(BaseModel):
    telefone: str
    mensagem: str
    nome_contato: str | None = None


class FeedbackPayload(BaseModel):
    cliente: str | None = None
    nome: str | None = None
    telefone: str | None = None
    telefone_cliente: str | None = None
    mensagem: str
    sentimento: str | None = None
    categoria: str | None = None
    urgencia: str | None = None
    resumo: str | None = None
    resumo_ia: str | None = None
    resposta_sugerida: str | None = None
    cliente_precisa_retorno: bool | None = None
    tipo: str | None = "texto"
    origem: str | None = "formulario"
    data: str | None = None


def exigir_supabase():
    if not supabase:
        raise HTTPException(
            status_code=500,
            detail=(
                "Banco Supabase nao configurado para operacoes seguras. Confira "
                "SUPABASE_URL e SUPABASE_SERVICE_ROLE_KEY no ambiente do backend."
            ),
        )
    return supabase


def criar_cliente_auth():
    if not SUPABASE_URL or not SUPABASE_ANON_KEY:
        raise HTTPException(
            status_code=500,
            detail=(
                "Supabase Auth nao configurado. Defina SUPABASE_ANON_KEY "
                "(ou mantenha SUPABASE_KEY para compatibilidade) no backend/.env."
            ),
        )
    return create_client(
        SUPABASE_URL,
        SUPABASE_ANON_KEY,
        options=criar_opcoes_supabase(),
    )


def exigir_supabase_admin():
    if not supabase_admin:
        raise HTTPException(
            status_code=500,
            detail=(
                "Cadastro por e-mail ainda nao configurado no backend. Adicione "
                "SUPABASE_SERVICE_ROLE_KEY ao backend/.env e reinicie o servidor."
            ),
        )
    return supabase_admin


def normalizar_email(email: str) -> str:
    return str(email or "").strip().lower()


def email_tem_formato_valido(email: str) -> bool:
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", str(email or "").strip()))


def normalizar_cnpj(cnpj: str) -> str:
    return re.sub(r"\D", "", str(cnpj or ""))


def validar_dados_cadastro(
    payload: CadastroPayload,
    *,
    verificar_funcionario: bool = True,
) -> tuple[dict, dict]:
    inicio_total = time.perf_counter()
    inicio = time.perf_counter()
    dados = {
        "nome": payload.nome.strip(),
        "email": normalizar_email(payload.email),
        "senha": payload.senha,
        "cargo": payload.cargo.strip() or "Funcionario",
        "cnpj": normalizar_cnpj(payload.cnpj),
        "token": payload.token.strip(),
    }

    if not all([
        dados["nome"],
        dados["email"],
        dados["senha"],
        dados["cnpj"],
        dados["token"],
    ]):
        raise HTTPException(
            status_code=400,
            detail="Preencha nome, e-mail, senha, CNPJ e token de cadastro.",
        )
    if not email_tem_formato_valido(dados["email"]):
        raise HTTPException(status_code=400, detail="Informe um e-mail valido.")
    if len(dados["cnpj"]) != 14:
        raise HTTPException(status_code=400, detail="Informe um CNPJ com 14 digitos.")
    if len(dados["senha"]) < 8:
        raise HTTPException(
            status_code=400,
            detail="A senha precisa ter pelo menos 8 caracteres.",
        )
    log_cadastro("validacao_local", inicio)

    inicio = time.perf_counter()
    try:
        empresa = buscar_empresa_por_cnpj(dados["cnpj"])
    except Exception as erro:
        raise HTTPException(
            status_code=500,
            detail=(
                "Nao foi possivel consultar a tabela empresas. Rode o SQL de "
                "configuracao e tente novamente."
            ),
        ) from erro
    finally:
        log_cadastro("validar_empresa", inicio)

    if not empresa or str(empresa.get("token_cadastro") or "").strip() != dados["token"]:
        raise HTTPException(status_code=400, detail="CNPJ ou token de cadastro invalido.")
    if str(empresa.get("status") or "").strip().lower() != "ativa":
        raise HTTPException(status_code=403, detail="Empresa inativa.")
    if verificar_funcionario:
        inicio = time.perf_counter()
        try:
            funcionario = buscar_funcionario(None, dados["email"])
        except Exception as erro:
            raise HTTPException(
                status_code=500,
                detail="Nao foi possivel consultar o cadastro do funcionario.",
            ) from erro
        finally:
            log_cadastro("consultar_funcionario", inicio)
        if funcionario:
            raise HTTPException(status_code=409, detail="E-mail ja cadastrado.")

    log_cadastro("validacao_total", inicio_total)
    return dados, empresa


def gerar_codigo_cadastro() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_codigo(email: str, codigo: str) -> str:
    if not CADASTRO_CODIGO_SECRET:
        raise HTTPException(
            status_code=500,
            detail=(
                "Defina CADASTRO_CODIGO_SECRET no backend/.env para proteger "
                "os codigos de confirmacao."
            ),
        )
    conteudo = f"{normalizar_email(email)}:{codigo}".encode("utf-8")
    return hmac.new(
        CADASTRO_CODIGO_SECRET.encode("utf-8"),
        conteudo,
        hashlib.sha256,
    ).hexdigest()


def enviar_codigo_email(
    email: str,
    codigo: str,
    *,
    idempotency_key: str | None = None,
) -> str:
    try:
        modo = enviar_codigo_confirmacao(
            email,
            codigo,
            idempotency_key=idempotency_key,
        )
    except EmailInvalidoError as erro:
        raise HTTPException(
            status_code=400,
            detail="Informe um e-mail valido para receber o codigo de confirmacao.",
        ) from erro
    except SMTPConfigError as erro:
        raise HTTPException(
            status_code=500,
            detail="Nao foi possivel enviar o e-mail de confirmacao. Verifique a configuracao SMTP.",
        ) from erro
    except SMTPAuthError as erro:
        raise HTTPException(
            status_code=502,
            detail="Nao foi possivel autenticar no servico de e-mail. Verifique as credenciais do Brevo.",
        ) from erro
    except EmailServiceError as erro:
        raise HTTPException(
            status_code=502,
            detail="Nao foi possivel enviar o e-mail de confirmacao. Tente novamente em instantes.",
        ) from erro
    except Exception as erro:
        raise HTTPException(
            status_code=502,
            detail="Nao foi possivel enviar o e-mail de confirmacao. Verifique a configuracao SMTP.",
        ) from erro

    return modo or "smtp"


def salvar_codigo_cadastro(email: str, codigo: str) -> dict:
    agora = datetime.now(timezone.utc)
    dados_codigo = {
        "email": normalizar_email(email),
        "codigo_hash": hash_codigo(email, codigo),
        "criado_em": agora.isoformat(),
        "expira_em": (agora + timedelta(minutes=CADASTRO_CODIGO_MINUTOS)).isoformat(),
        "usado": False,
    }
    try:
        resposta = (
            exigir_supabase_admin()
            .table("cadastro_email_codigos")
            .insert(dados_codigo)
            .execute()
        )
    except HTTPException:
        raise
    except Exception as erro:
        raise HTTPException(
            status_code=500,
            detail=(
                "Nao foi possivel salvar o codigo de confirmacao. Rode o SQL "
                "que cria public.cadastro_email_codigos."
            ),
        ) from erro
    registro = resposta.data[0] if resposta.data else None
    if not registro or not registro.get("id"):
        raise HTTPException(
            status_code=500,
            detail="Nao foi possivel confirmar o armazenamento seguro do codigo.",
        )
    return registro


def buscar_codigos_confirmacao(email: str) -> list[dict]:
    try:
        resposta = (
            exigir_supabase_admin()
            .table("cadastro_email_codigos")
            .select("id,email,codigo_hash,criado_em,expira_em,usado")
            .eq("email", normalizar_email(email))
            .order("criado_em", desc=True)
            .limit(10)
            .execute()
        )
    except HTTPException:
        raise
    except Exception as erro:
        raise HTTPException(
            status_code=500,
            detail="Nao foi possivel consultar o codigo de confirmacao.",
        ) from erro
    return list(resposta.data or [])


def buscar_codigo_pendente(email: str) -> dict | None:
    return next(
        (registro for registro in buscar_codigos_confirmacao(email) if not registro.get("usado")),
        None,
    )


def buscar_tentativas_codigo_recentes(email: str) -> list[dict]:
    desde = datetime.now(timezone.utc) - timedelta(
        minutes=CADASTRO_REENVIO_JANELA_MINUTOS
    )
    try:
        resposta = (
            exigir_supabase_admin()
            .table("cadastro_email_codigos")
            .select("id,criado_em,usado")
            .eq("email", normalizar_email(email))
            .gte("criado_em", desde.isoformat())
            .order("criado_em", desc=True)
            .limit(CADASTRO_REENVIO_LIMITE)
            .execute()
        )
    except HTTPException:
        raise
    except Exception as erro:
        raise HTTPException(
            status_code=500,
            detail="Nao foi possivel validar o limite de envio do codigo.",
        ) from erro
    return list(resposta.data or [])


def validar_limite_codigo(email: str) -> None:
    tentativas = buscar_tentativas_codigo_recentes(email)
    if len(tentativas) >= CADASTRO_REENVIO_LIMITE:
        raise HTTPException(
            status_code=429,
            detail=(
                "Limite de envios atingido. Aguarde "
                f"{CADASTRO_REENVIO_JANELA_MINUTOS} minutos e tente novamente."
            ),
        )
    if not tentativas:
        return
    criado_em = datetime.fromisoformat(
        str(tentativas[0].get("criado_em") or "").replace("Z", "+00:00")
    )
    if criado_em.tzinfo is None:
        criado_em = criado_em.replace(tzinfo=timezone.utc)
    restante = CADASTRO_REENVIO_INTERVALO_SEGUNDOS - int(
        (datetime.now(timezone.utc) - criado_em).total_seconds()
    )
    if restante > 0:
        raise HTTPException(
            status_code=429,
            detail=f"Aguarde {restante} segundos antes de solicitar outro codigo.",
        )


def marcar_codigo_usado(codigo_id: str) -> None:
    (
        exigir_supabase_admin()
        .table("cadastro_email_codigos")
        .update({"usado": True})
        .eq("id", codigo_id)
        .execute()
    )


def invalidar_codigos_anteriores(email: str, codigo_id_atual: str) -> None:
    (
        exigir_supabase_admin()
        .table("cadastro_email_codigos")
        .update({"usado": True})
        .eq("email", normalizar_email(email))
        .eq("usado", False)
        .neq("id", codigo_id_atual)
        .execute()
    )


def emitir_codigo_cadastro(dados: dict) -> str:
    inicio = time.perf_counter()
    validar_limite_codigo(dados["email"])
    log_cadastro("validar_limite_codigo", inicio)

    codigo = gerar_codigo_cadastro()
    inicio = time.perf_counter()
    registro = salvar_codigo_cadastro(dados["email"], codigo)
    log_cadastro("salvar_codigo", inicio)
    codigo_id = str(registro["id"])

    inicio = time.perf_counter()
    try:
        modo_envio = enviar_codigo_email(
            dados["email"],
            codigo,
            idempotency_key=codigo_id,
        )
    except Exception:
        try:
            marcar_codigo_usado(codigo_id)
        except Exception as erro_cancelamento:
            log_insight(
                "cadastro_funcionario etapa=cancelar_codigo_nao_enviado "
                f"resultado=falha tipo={type(erro_cancelamento).__name__}"
            )
        log_cadastro("enviar_email", inicio, resultado="falha")
        raise
    log_cadastro("enviar_email", inicio, resultado="aceito")

    inicio = time.perf_counter()
    try:
        invalidar_codigos_anteriores(dados["email"], codigo_id)
    except Exception as erro:
        try:
            marcar_codigo_usado(codigo_id)
        except Exception:
            pass
        log_cadastro("invalidar_codigos_anteriores", inicio, resultado="falha")
        raise HTTPException(
            status_code=500,
            detail="O e-mail foi processado, mas o codigo nao foi ativado com seguranca. Solicite novamente.",
        ) from erro
    log_cadastro("invalidar_codigos_anteriores", inicio, resultado="sucesso")
    return modo_envio


def criar_usuario_confirmado(dados: dict, empresa: dict):
    try:
        resposta = exigir_supabase_admin().auth.admin.create_user({
            "email": dados["email"],
            "password": dados["senha"],
            "email_confirm": True,
            "user_metadata": {
                "nome": dados["nome"],
                "cargo": dados["cargo"],
            },
            "app_metadata": {
                "empresa_id": str(empresa["id"]),
            },
        })
    except Exception as erro:
        detalhe = mensagem_erro_auth(erro, "cadastro")
        raise HTTPException(
            status_code=409 if "ja possui uma conta" in detalhe.lower() else 400,
            detail=detalhe,
        ) from erro

    user = resposta.user if resposta else None
    if not user:
        raise HTTPException(
            status_code=500,
            detail="O Supabase Auth nao retornou o usuario criado.",
        )
    return user


def buscar_usuario_auth_por_email(email: str):
    admin = exigir_supabase_admin().auth.admin
    pagina = 1
    while pagina <= 10:
        usuarios = admin.list_users(page=pagina, per_page=1000) or []
        usuario = next(
            (
                item
                for item in usuarios
                if normalizar_email(getattr(item, "email", "")) == normalizar_email(email)
            ),
            None,
        )
        if usuario:
            return usuario
        if len(usuarios) < 1000:
            break
        pagina += 1
    return None


def email_existe_no_auth(email: str) -> bool:
    return buscar_usuario_auth_por_email(email) is not None


def preparar_usuario_auth_cadastro(dados: dict, empresa: dict):
    inicio = time.perf_counter()
    try:
        usuario = criar_usuario_confirmado(dados, empresa)
        log_cadastro("supabase_auth", inicio, resultado="criado")
        return usuario, True
    except HTTPException as erro:
        if erro.status_code != 409:
            log_cadastro("supabase_auth", inicio, resultado="falha")
            raise

    usuario = buscar_usuario_auth_por_email(dados["email"])
    if not usuario:
        log_cadastro("supabase_auth_recuperar", inicio, resultado="nao_encontrado")
        raise HTTPException(
            status_code=409,
            detail="Este e-mail ja possui uma conta, mas ela nao pode ser recuperada automaticamente.",
        )

    try:
        resposta = exigir_supabase_admin().auth.admin.update_user_by_id(
            str(usuario.id),
            {
                "password": dados["senha"],
                "email_confirm": True,
                "user_metadata": {
                    "nome": dados["nome"],
                    "cargo": dados["cargo"],
                },
                "app_metadata": {
                    "empresa_id": str(empresa["id"]),
                },
            },
        )
    except Exception as erro:
        log_cadastro("supabase_auth_recuperar", inicio, resultado="falha")
        raise HTTPException(
            status_code=502,
            detail="Nao foi possivel recuperar o cadastro incompleto no Supabase Auth.",
        ) from erro
    usuario_atualizado = resposta.user if resposta else None
    if not usuario_atualizado:
        raise HTTPException(
            status_code=502,
            detail="O Supabase Auth nao confirmou a recuperacao do cadastro incompleto.",
        )
    log_cadastro("supabase_auth_recuperar", inicio, resultado="recuperado")
    return usuario_atualizado, False


def criar_registro_funcionario(
    user,
    funcionario: dict,
    *,
    remover_auth_em_falha: bool = True,
) -> dict:
    try:
        resposta = (
            exigir_supabase_admin()
            .table("funcionarios")
            .insert(funcionario)
            .execute()
        )
        return resposta.data[0] if resposta.data else funcionario
    except Exception as erro_funcionario:
        try:
            existente = buscar_funcionario(None, funcionario.get("email"))
        except Exception:
            existente = None
        if existente:
            mesmo_usuario = str(existente.get("id")) == str(funcionario.get("id"))
            mesma_empresa = str(existente.get("empresa_id")) == str(
                funcionario.get("empresa_id")
            )
            if mesmo_usuario and mesma_empresa:
                log_insight(
                    "cadastro_funcionario etapa=salvar_funcionario "
                    "resultado=idempotente"
                )
                return existente
            raise HTTPException(
                status_code=409,
                detail="Este e-mail ja esta vinculado a outro cadastro de funcionario.",
            ) from erro_funcionario

        if not remover_auth_em_falha:
            raise HTTPException(
                status_code=503,
                detail=(
                    "O cadastro incompleto foi localizado, mas o vinculo do funcionario "
                    "nao pode ser concluido. Tente novamente em instantes."
                ),
            ) from erro_funcionario

        rollback_concluido = False
        try:
            exigir_supabase_admin().auth.admin.delete_user(str(user.id))
            rollback_concluido = True
        except Exception:
            pass

        if rollback_concluido:
            detalhe = (
                "Erro ao criar funcionario. O usuario criado no Supabase Auth "
                "foi removido automaticamente; confira public.funcionarios e "
                "tente novamente."
            )
        else:
            log_insight(
                "cadastro_funcionario etapa=rollback_auth resultado=falha "
                "acao=recuperacao_automatica_disponivel"
            )
            detalhe = (
                "Cadastro incompleto detectado: o usuario foi criado no Supabase "
                "Auth, mas o registro em public.funcionarios falhou e nao foi "
                "possivel reverter automaticamente. Tente novamente para concluir "
                "o vinculo com seguranca."
            )

        raise HTTPException(status_code=500, detail=detalhe) from erro_funcionario


def mensagem_erro_auth(erro: Exception, operacao: str) -> str:
    texto = str(erro).lower()

    if "invalid login credentials" in texto:
        return "E-mail ou senha invalidos."
    if "email not confirmed" in texto:
        return "Confirme o e-mail antes de entrar ou desative a confirmacao de e-mail no Supabase para a apresentacao."
    if "user already registered" in texto or "already been registered" in texto:
        return "Este e-mail ja possui uma conta. Faca login ou use outro e-mail."
    if "password" in texto and ("6" in texto or "weak" in texto):
        return "A senha nao atende aos requisitos do Supabase. Use pelo menos 8 caracteres."
    if "rate limit" in texto or "too many" in texto:
        return "Muitas tentativas de autenticacao. Aguarde alguns minutos e tente novamente."

    return f"Nao foi possivel concluir o {operacao} no Supabase Auth."


def erro_auth_usuario_inexistente(erro: Exception) -> bool:
    texto = str(erro).lower()
    return any(
        trecho in texto
        for trecho in (
            "user not found",
            "email not found",
            "no user found",
            "usuario nao encontrado",
        )
    )


def mensagem_erro_redefinicao(erro: Exception) -> tuple[int, str]:
    texto = str(erro).lower()
    if any(
        trecho in texto
        for trecho in (
            "same password",
            "different from the old password",
            "new password should be different",
            "password must be different",
        )
    ):
        return 400, "A nova senha deve ser diferente da senha anterior."
    if "weak password" in texto or (
        "password" in texto
        and any(trecho in texto for trecho in ("at least", "characters", "length"))
    ):
        return 400, "A nova senha nao atende aos requisitos de seguranca do Supabase."
    if any(
        trecho in texto
        for trecho in (
            "expired",
            "invalid token",
            "invalid refresh token",
            "refresh token not found",
            "session missing",
            "session not found",
            "jwt",
        )
    ):
        return 400, "O link de recuperacao e invalido ou expirou. Solicite um novo link."
    return 400, "Nao foi possivel validar o link de recuperacao. Solicite um novo link."


def buscar_empresa_por_cnpj(cnpj: str) -> dict | None:
    resposta = (
        exigir_supabase()
        .table("empresas")
        .select("id,nome,cnpj,token_cadastro,status")
        .eq("cnpj", cnpj)
        .limit(1)
        .execute()
    )
    return resposta.data[0] if resposta.data else None


def buscar_funcionario(usuario_id: str | None, email: str | None) -> dict | None:
    client = exigir_supabase()

    if usuario_id:
        resposta = (
            client
            .table("funcionarios")
            .select("id,empresa_id,nome,email,cargo,criado_em")
            .eq("id", usuario_id)
            .limit(1)
            .execute()
        )
        if resposta.data:
            return resposta.data[0]

    if email:
        resposta = (
            client
            .table("funcionarios")
            .select("id,empresa_id,nome,email,cargo,criado_em")
            .eq("email", normalizar_email(email))
            .limit(1)
            .execute()
        )
        if resposta.data:
            return resposta.data[0]

    return None


def buscar_empresa_por_id(empresa_id: str) -> dict | None:
    resposta = (
        exigir_supabase()
        .table("empresas")
        .select("id,nome,cnpj,status,criado_em")
        .eq("id", empresa_id)
        .limit(1)
        .execute()
    )
    return resposta.data[0] if resposta.data else None


def dados_sessao(session) -> dict:
    return {
        "access_token": session.access_token,
        "refresh_token": session.refresh_token,
        "expires_at": getattr(session, "expires_at", None),
        "token_type": getattr(session, "token_type", None) or "bearer",
    }


def montar_usuario_logado(user) -> dict:
    funcionario = buscar_funcionario(str(user.id), user.email)
    if not funcionario:
        raise HTTPException(
            status_code=403,
            detail=(
                "Usuario autenticado, mas nao existe registro correspondente "
                "na tabela funcionarios. Refaca o cadastro ou corrija o vinculo."
            ),
        )

    empresa_id = funcionario.get("empresa_id")
    empresa = buscar_empresa_por_id(empresa_id) if empresa_id else None
    if not empresa:
        raise HTTPException(status_code=403, detail="Funcionario sem empresa valida vinculada.")
    if str(empresa.get("status") or "").strip().lower() != "ativa":
        raise HTTPException(
            status_code=403,
            detail="A empresa vinculada a este usuario nao esta ativa.",
        )

    return {"funcionario": funcionario, "empresa": empresa}


def extrair_bearer(authorization: str | None) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=401,
            detail="Sessao ausente. Faca login para acessar o painel.",
        )

    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Sessao invalida.")
    return token


def usuario_autenticado(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
) -> dict:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=401,
            detail="Sessao ausente. Faca login para acessar o painel.",
        )

    token = credentials.credentials.strip()
    if token.lower().startswith("bearer "):
        token = token.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Sessao invalida.")

    try:
        resposta = criar_cliente_auth().auth.get_user(token)
        user = resposta.user if resposta else None
    except Exception as erro:
        raise HTTPException(
            status_code=401,
            detail="Sessao expirada ou invalida. Faca login novamente.",
        ) from erro

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Sessao expirada ou invalida. Faca login novamente.",
        )

    dados = montar_usuario_logado(user)
    dados["user"] = user
    return dados


def resposta_json_http(url: str, payload: dict, headers: dict, timeout: int = 30) -> dict:
    dados = json.dumps(payload).encode("utf-8")
    requisicao = urllib.request.Request(
        url,
        data=dados,
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    with urllib.request.urlopen(requisicao, timeout=timeout) as resposta:
        conteudo = resposta.read().decode("utf-8")
        return json.loads(conteudo) if conteudo else {}


def registrar_envio_whatsapp(
    *,
    telefone: str,
    mensagem: str | None,
    tipo: str,
    status: str,
    modo: str,
    empresa_id: str | None = None,
    resposta_meta: dict | None = None,
    erro: str | None = None,
) -> dict | None:
    try:
        resposta = (
            exigir_supabase()
            .table("whatsapp_envios")
            .insert({
                "empresa_id": empresa_id,
                "telefone": telefone,
                "mensagem": mensagem,
                "tipo": tipo,
                "status": status,
                "modo": modo,
                "resposta_meta": resposta_meta,
                "erro": erro,
            })
            .execute()
        )
        return resposta.data[0] if resposta.data else None
    except Exception as exc:
        print(f"[InSight] Falha ao registrar envio WhatsApp: {exc}", flush=True)
        return None


def resultado_envio_whatsapp(
    *,
    status: str,
    telefone: str,
    modo: str,
    enviado: bool = False,
    codigo: str | None = None,
    categoria: str | None = None,
    motivo: str | None = None,
    temporario: bool = False,
    log: dict | None = None,
    resposta_meta: dict | None = None,
) -> dict:
    """Contrato interno sem ambiguidades para qualquer tentativa de envio."""
    return {
        # Mantida por compatibilidade com consumidores existentes.
        "sucesso": enviado or status == "simulado",
        "enviado": enviado,
        "modo": modo,
        "status": status,
        "codigo": str(codigo) if codigo is not None else None,
        "categoria": categoria or status,
        "motivo": motivo,
        "temporario": temporario,
        "telefone": telefone,
        "log": log,
        "resposta_meta": resposta_meta,
    }


def extrair_erro_meta(corpo: str | bytes | None) -> dict:
    """Extrai somente campos seguros; nunca devolve o corpo bruto da Meta."""
    if isinstance(corpo, bytes):
        corpo = corpo.decode("utf-8", errors="replace")
    try:
        dados = json.loads(str(corpo or "{}"))
    except (TypeError, ValueError, json.JSONDecodeError):
        return {}
    erro = dados.get("error") if isinstance(dados, dict) else None
    if not isinstance(erro, dict):
        return {}
    error_data = erro.get("error_data") if isinstance(erro.get("error_data"), dict) else {}
    return {
        "codigo": erro.get("code"),
        "subcodigo": erro.get("error_subcode"),
        "titulo": str(error_data.get("title") or "")[:160],
        "detalhes": str(error_data.get("details") or erro.get("message") or "")[:300],
    }


def classificar_falha_meta(
    *,
    http_status: int | None = None,
    corpo: str | bytes | None = None,
    excecao: Exception | None = None,
) -> dict:
    dados = extrair_erro_meta(corpo)
    codigo = dados.get("codigo")
    descricao = " ".join(
        str(valor or "") for valor in (dados.get("titulo"), dados.get("detalhes"))
    ).lower()

    if str(codigo) == "131031" or "business account locked" in descricao:
        return {
            "status": "bloqueado_meta",
            "categoria": "conta_comercial_bloqueada",
            "codigo": "131031",
            "motivo": "Conta comercial bloqueada pela Meta.",
            "temporario": False,
        }

    if http_status == 429:
        return {
            "status": "falha_temporaria",
            "categoria": "limite_meta",
            "codigo": str(codigo or 429),
            "motivo": "Limite temporario da API da Meta.",
            "temporario": True,
        }
    if http_status in {500, 503}:
        return {
            "status": "falha_temporaria",
            "categoria": "indisponibilidade_meta",
            "codigo": str(codigo or http_status),
            "motivo": "Servico da Meta temporariamente indisponivel.",
            "temporario": True,
        }
    if http_status in {401, 403}:
        return {
            "status": "erro_configuracao",
            "categoria": "autenticacao_ou_permissao_meta",
            "codigo": str(codigo or http_status),
            "motivo": "Credencial invalida ou sem permissao na Meta.",
            "temporario": False,
        }
    if http_status == 400:
        return {
            "status": "erro_desconhecido",
            "categoria": "requisicao_rejeitada_meta",
            "codigo": str(codigo or 400),
            "motivo": "A Meta rejeitou a requisicao de envio.",
            "temporario": False,
        }

    timeout = isinstance(excecao, (TimeoutError, socket.timeout))
    if isinstance(excecao, urllib.error.URLError):
        timeout = timeout or isinstance(excecao.reason, (TimeoutError, socket.timeout))
    if timeout:
        return {
            "status": "falha_temporaria",
            "categoria": "timeout_meta",
            "codigo": "timeout",
            "motivo": "Tempo limite excedido ao acessar a Meta.",
            "temporario": True,
        }
    if isinstance(excecao, urllib.error.URLError):
        return {
            "status": "falha_temporaria",
            "categoria": "indisponibilidade_meta",
            "codigo": "indisponivel",
            "motivo": "Nao foi possivel acessar o servico da Meta.",
            "temporario": True,
        }
    return {
        "status": "erro_desconhecido",
        "categoria": "erro_desconhecido_meta",
        "codigo": str(codigo) if codigo is not None else None,
        "motivo": "Falha desconhecida ao enviar pela Meta.",
        "temporario": False,
    }


def enviar_mensagem_whatsapp(
    telefone: str,
    mensagem: str,
    empresa_id: str | None = None,
    tipo: str = "texto",
    modo_demonstracao: bool = False,
) -> dict:
    telefone_limpo = re.sub(r"\D", "", str(telefone or ""))
    mensagem_limpa = str(mensagem or "").strip()
    modo = WHATSAPP_SEND_MODE if WHATSAPP_SEND_MODE in {"mock", "meta"} else "mock"

    if not telefone_limpo:
        raise HTTPException(status_code=400, detail="Telefone e obrigatorio.")
    if not mensagem_limpa:
        raise HTTPException(status_code=400, detail="Mensagem e obrigatoria.")

    if not WHATSAPP_SEND_RESPONSES and not modo_demonstracao:
        log_insight("Resposta WhatsApp bloqueada por WHATSAPP_SEND_RESPONSES=false.")
        return resultado_envio_whatsapp(
            status="desabilitado",
            telefone=telefone_limpo,
            modo=modo,
            categoria="respostas_desabilitadas",
            motivo="Resposta preparada, mas o envio de respostas esta desabilitado.",
        )

    if not WHATSAPP_SEND_ENABLED and not modo_demonstracao:
        log_insight("Envio WhatsApp desabilitado por configuracao.")
        return resultado_envio_whatsapp(
            status="desabilitado",
            telefone=telefone_limpo,
            modo=modo,
            categoria="envio_desabilitado",
            motivo="Resposta preparada, mas o envio externo esta desabilitado.",
        )

    if modo == "mock" or modo_demonstracao:
        motivo = (
            "Modo de demonstracao. Resposta externa nao enviada."
            if modo_demonstracao
            else "Envio simulado para desenvolvimento. Resposta externa nao enviada."
        )
        log = registrar_envio_whatsapp(
            empresa_id=empresa_id,
            telefone=telefone_limpo,
            mensagem=mensagem_limpa,
            tipo=tipo,
            status="simulado",
            modo="demonstracao" if modo_demonstracao else modo,
            resposta_meta={"simulado": True, "origem": "demonstracao" if modo_demonstracao else "desenvolvimento"},
        )
        log_insight(motivo)
        return resultado_envio_whatsapp(
            status="simulado",
            telefone=telefone_limpo,
            modo="demonstracao" if modo_demonstracao else modo,
            categoria="modo_demonstracao" if modo_demonstracao else "simulacao_desenvolvimento",
            motivo=motivo,
            log=log,
        )

    if not WHATSAPP_ACCESS_TOKEN or not WHATSAPP_PHONE_NUMBER_ID:
        erro = "Credenciais de envio da Meta ausentes no backend."
        registrar_envio_whatsapp(
            empresa_id=empresa_id,
            telefone=telefone_limpo,
            mensagem=mensagem_limpa,
            tipo=tipo,
            status="erro_configuracao",
            modo=modo,
            erro=erro,
        )
        log_insight("Resposta WhatsApp nao enviada: erro de configuracao da Meta.")
        return resultado_envio_whatsapp(
            status="erro_configuracao",
            telefone=telefone_limpo,
            modo=modo,
            categoria="credenciais_meta_ausentes",
            motivo=erro,
        )

    url = (
        f"https://graph.facebook.com/{WHATSAPP_API_VERSION}/"
        f"{WHATSAPP_PHONE_NUMBER_ID}/messages"
    )
    payload = {
        "messaging_product": "whatsapp",
        "to": telefone_limpo,
        "type": "text",
        "text": {
            "preview_url": False,
            "body": mensagem_limpa,
        },
    }

    try:
        log_insight(
            "Enviando resposta WhatsApp pela Meta: "
            f"destinatario={mascarar_telefone(telefone_limpo)}, "
            "phone_number_id="
            f"{mascarar_identificador(WHATSAPP_PHONE_NUMBER_ID)}, "
            f"graph_version={WHATSAPP_API_VERSION}"
        )
        resposta_meta = resposta_json_http(
            url,
            payload,
            {"Authorization": f"Bearer {WHATSAPP_ACCESS_TOKEN}"},
            timeout=30,
        )
        message_id = (
            resposta_meta.get("messages", [{}])[0].get("id")
            if isinstance(resposta_meta, dict)
            else None
        )
        if not message_id:
            falha = {
                "status": "erro_desconhecido",
                "categoria": "resposta_meta_invalida",
                "codigo": None,
                "motivo": "Resposta da Meta sem identificador de mensagem.",
                "temporario": False,
            }
            raise ValueError(falha["motivo"])
        log_insight(
            "Meta aceitou envio WhatsApp: "
            f"destinatario={mascarar_telefone(telefone_limpo)}, "
            f"message_id={mascarar_identificador(message_id)}, "
            "aguardando status via webhook."
        )
        log = registrar_envio_whatsapp(
            empresa_id=empresa_id,
            telefone=telefone_limpo,
            mensagem=mensagem_limpa,
            tipo=tipo,
            status="enviado",
            modo=modo,
            resposta_meta=resposta_meta,
        )
        return resultado_envio_whatsapp(
            status="enviado",
            telefone=telefone_limpo,
            modo=modo,
            enviado=True,
            categoria="envio_realizado",
            log=log,
            resposta_meta=resposta_meta,
        )
    except urllib.error.HTTPError as exc:
        corpo = exc.read().decode("utf-8", errors="replace")
        falha = classificar_falha_meta(http_status=exc.code, corpo=corpo, excecao=exc)
    except Exception as exc:
        falha = classificar_falha_meta(excecao=exc)

    erro_seguro = (
        f"categoria={falha['categoria']}; codigo={falha.get('codigo') or 'ausente'}; "
        f"motivo={falha['motivo']}"
    )
    log = registrar_envio_whatsapp(
        empresa_id=empresa_id,
        telefone=telefone_limpo,
        mensagem=mensagem_limpa,
        tipo=tipo,
        status=falha["status"],
        modo=modo,
        erro=erro_seguro,
    )
    log_insight("Resposta WhatsApp nao enviada.")
    log_insight(f"Motivo: {falha['motivo']}")
    if falha.get("codigo"):
        log_insight(f"Codigo Meta: {falha['codigo']}.")
    return resultado_envio_whatsapp(
        telefone=telefone_limpo,
        modo=modo,
        log=log,
        **falha,
    )


def limpar_json_ia(texto: str) -> dict:
    conteudo = str(texto or "").strip()
    conteudo = re.sub(r"^```(?:json)?", "", conteudo, flags=re.IGNORECASE).strip()
    conteudo = re.sub(r"```$", "", conteudo).strip()
    inicio = conteudo.find("{")
    fim = conteudo.rfind("}")
    if inicio >= 0 and fim >= inicio:
        conteudo = conteudo[inicio:fim + 1]
    return json.loads(conteudo)


def limitar_opcao(valor: str, opcoes: set[str], padrao: str) -> str:
    valor_normalizado = str(valor or "").strip().lower()
    return valor_normalizado if valor_normalizado in opcoes else padrao


def analisar_feedback_fallback(mensagem: str, erro: str | None = None) -> dict:
    texto = str(mensagem or "").lower()
    sentimento = analisar_sentimento(texto)

    if any(p in texto for p in ["demora", "demorou", "atras", "lento", "espera", "prazo"]):
        categoria = "demora"
    elif any(p in texto for p in ["suporte", "resolver", "problema", "erro", "falha"]):
        categoria = "suporte"
    elif any(p in texto for p in ["preco", "caro", "valor", "cobran"]):
        categoria = "preco"
    elif any(p in texto for p in ["qualidade", "produto", "servico"]):
        categoria = "qualidade"
    elif any(p in texto for p in ["parabens", "excelente", "otimo", "gostei", "obrigado", "obrigada"]):
        categoria = "elogio"
    elif sentimento == "negativo":
        categoria = "reclamacao"
    elif any(p in texto for p in ["atendimento", "atendente", "educado"]):
        categoria = "atendimento"
    else:
        categoria = "outro"

    urgencia = "baixa"
    if any(p in texto for p in ["urgente", "cancelar", "reembolso", "processo", "nunca mais"]):
        urgencia = "alta"
    elif sentimento == "negativo" or any(p in texto for p in ["problema", "demora", "falha"]):
        urgencia = "media"

    resumo_base = str(mensagem or "").strip()
    resumo = resumo_base[:140] + ("..." if len(resumo_base) > 140 else "")
    if not resumo:
        resumo = "Feedback recebido sem detalhes suficientes."

    trecho_resposta = re.sub(r"\s+", " ", resumo_base).strip()
    if len(trecho_resposta) > 110:
        trecho_resposta = trecho_resposta[:110].rstrip(" ,.;:-") + "..."
    trecho_resposta = trecho_resposta or "a situacao informada"

    if sentimento == "negativo":
        resposta = (
            f'Ola! Sentimos muito pela situacao relatada: "{trecho_resposta}". '
            "Vamos verificar o ocorrido com atencao."
        )
    elif sentimento == "neutro":
        resposta = (
            f'Ola! Obrigado por compartilhar sua mensagem: "{trecho_resposta}". '
            "Vamos analisar as informacoes com atencao."
        )
    else:
        resposta = ""

    return {
        "sentimento": sentimento,
        "categoria": categoria,
        "urgencia": urgencia,
        "resumo": resumo,
        "resposta_sugerida": resposta,
        "ia_modelo": "fallback",
        "ia_processado_em": datetime.now(timezone.utc).isoformat(),
        "ia_erro": erro,
    }


def analisar_feedback_com_ia(mensagem: str) -> dict:
    return analisar_feedback_ia(mensagem)


def normalizar_telefone(telefone: str | None) -> str:
    return re.sub(r"\D", "", str(telefone or ""))


def normalizar_texto_conversa(texto: str | None) -> str:
    sem_acentos = unicodedata.normalize("NFKD", str(texto or ""))
    sem_acentos = "".join(c for c in sem_acentos if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sem_acentos.strip().lower())


def mensagem_inicio_conversa(texto: str | None) -> bool:
    normalizado = normalizar_texto_conversa(texto)
    normalizado = re.sub(r"[^\w\s]", "", normalizado).strip()
    if not normalizado:
        return False
    inicios = {
        "oi",
        "ola",
        "olá",
        "bom dia",
        "boa tarde",
        "boa noite",
        "tudo bem",
        "menu",
        "inicio",
        "iniciar",
        "comecar",
        "começar",
    }
    if normalizado in inicios:
        return True
    return len(normalizado) <= 20 and any(
        normalizado.startswith(prefixo)
        for prefixo in ("oi ", "ola ", "bom dia", "boa tarde", "boa noite")
    )


def mensagem_deve_ser_feedback(texto: str | None, tipo: str) -> bool:
    if tipo == "audio":
        return True
    return not mensagem_inicio_conversa(texto)


def gerar_id_feedback_whatsapp(message_id: str | None) -> str | None:
    identificador = str(message_id or "").strip()
    if not identificador:
        return None
    return str(uuid.uuid5(WHATSAPP_FEEDBACK_NAMESPACE, identificador))


def limpar_ids_whatsapp_em_processamento() -> None:
    agora = datetime.now(timezone.utc)
    expirados = [
        message_id
        for message_id, criado_em in WHATSAPP_MESSAGE_IDS_EM_PROCESSAMENTO.items()
        if (agora - criado_em).total_seconds() > 3600
    ]
    for message_id in expirados:
        WHATSAPP_MESSAGE_IDS_EM_PROCESSAMENTO.pop(message_id, None)


def marcar_mensagem_whatsapp_em_processamento(message_id: str | None) -> bool:
    identificador = str(message_id or "").strip()
    if not identificador:
        return True
    limpar_ids_whatsapp_em_processamento()
    if identificador in WHATSAPP_MESSAGE_IDS_EM_PROCESSAMENTO:
        return False
    WHATSAPP_MESSAGE_IDS_EM_PROCESSAMENTO[identificador] = datetime.now(timezone.utc)
    return True


def buscar_feedback_por_id(feedback_id: str | None) -> dict | None:
    if not feedback_id:
        return None
    try:
        resposta = (
            exigir_supabase()
            .table("feedbacks")
            .select("id,empresa_id,telefone,tipo,data")
            .eq("id", feedback_id)
            .limit(1)
            .execute()
        )
        return resposta.data[0] if resposta.data else None
    except Exception as erro:
        log_insight(
            "Falha ao verificar duplicidade do feedback WhatsApp: "
            f"{type(erro).__name__}"
        )
        return None


def mime_audio_suportado(mime_type: str | None) -> bool:
    mime = str(mime_type or "").split(";")[0].strip().lower()
    return mime.startswith(WHATSAPP_AUDIO_MIME_PREFIXES) or mime in WHATSAPP_AUDIO_MIME_EXTRAS


def consultar_midia_whatsapp(media_id: str) -> dict:
    if not WHATSAPP_ACCESS_TOKEN:
        raise RuntimeError("WHATSAPP_ACCESS_TOKEN ausente para consultar midia do WhatsApp.")

    url = f"https://graph.facebook.com/{WHATSAPP_API_VERSION}/{media_id}"
    try:
        with httpx.Client(timeout=20) as client:
            resposta = client.get(url, headers={"Authorization": f"Bearer {WHATSAPP_ACCESS_TOKEN}"})
    except httpx.HTTPError as erro:
        raise RuntimeError(f"Falha ao consultar URL da midia: {erro}") from erro

    if resposta.status_code in {401, 403}:
        raise RuntimeError("Token da Meta invalido ou sem permissao para a midia.")
    if resposta.status_code >= 400:
        raise RuntimeError(f"Falha ao consultar URL da midia. HTTP {resposta.status_code}.")

    dados = resposta.json()
    if not dados.get("url"):
        raise RuntimeError("Graph API nao retornou URL da midia.")
    return dados


def baixar_bytes_midia_whatsapp(media_url: str) -> bytes:
    if not WHATSAPP_ACCESS_TOKEN:
        raise RuntimeError("WHATSAPP_ACCESS_TOKEN ausente para baixar midia do WhatsApp.")

    limite_bytes = int(MAX_WHATSAPP_AUDIO_MB * 1024 * 1024)
    try:
        with httpx.Client(timeout=60) as client:
            with client.stream("GET", media_url, headers={"Authorization": f"Bearer {WHATSAPP_ACCESS_TOKEN}"}) as resposta:
                if resposta.status_code in {401, 403}:
                    raise RuntimeError("Token da Meta invalido ou sem permissao para baixar a midia.")
                if resposta.status_code >= 400:
                    raise RuntimeError(f"Falha no download da midia. HTTP {resposta.status_code}.")

                partes = []
                tamanho = 0
                for bloco in resposta.iter_bytes():
                    if not bloco:
                        continue
                    tamanho += len(bloco)
                    if tamanho > limite_bytes:
                        raise RuntimeError(f"Arquivo de audio acima do limite de {MAX_WHATSAPP_AUDIO_MB:g} MB.")
                    partes.append(bloco)
    except httpx.HTTPError as erro:
        raise RuntimeError(f"Falha no download da midia: {erro}") from erro

    audio = b"".join(partes)
    if not audio:
        raise RuntimeError("Audio vazio recebido da Meta.")
    return audio


def analisar_audio_whatsapp(mensagem: dict) -> dict:
    log_insight("[WHATSAPP AUDIO] Audio recebido")
    if not ENABLE_AUDIO_ANALYSIS:
        raise RuntimeError("Analise de audio desativada por ENABLE_AUDIO_ANALYSIS.")

    media_id = str(mensagem.get("media_id") or "").strip()
    if not media_id:
        raise RuntimeError("Media ID ausente na mensagem de audio.")
    log_insight("[WHATSAPP AUDIO] Media ID obtido")

    mime_type = str(mensagem.get("mime_type") or "").strip()
    if mime_type and not mime_audio_suportado(mime_type):
        raise RuntimeError(f"MIME type nao suportado: {mime_type}.")

    dados_midia = consultar_midia_whatsapp(media_id)
    mime_final = str(mime_type or dados_midia.get("mime_type") or "audio/ogg").strip()
    if not mime_audio_suportado(mime_final):
        raise RuntimeError(f"MIME type nao suportado: {mime_final}.")

    audio_bytes = baixar_bytes_midia_whatsapp(dados_midia["url"])
    log_insight("[WHATSAPP AUDIO] Download concluido")
    log_insight("[WHATSAPP AUDIO] Enviando para o Gemini")
    analise = analisar_audio_feedback_ia(
        audio_bytes,
        mime_final,
        nome_arquivo=f"{media_id}.audio",
    )
    log_insight("[WHATSAPP AUDIO] Analise concluida")

    analise["whatsapp_media_id"] = media_id
    analise["mime_type"] = mime_final
    analise["sha256"] = mensagem.get("sha256") or dados_midia.get("sha256")
    analise["voice"] = mensagem.get("voice")
    return analise


def buscar_cliente_whatsapp(empresa_id: str, telefone: str) -> dict | None:
    resposta = (
        exigir_supabase()
        .table("clientes")
        .select("id,empresa_id,nome,telefone,local_atendimento,criado_em,atualizado_em")
        .eq("empresa_id", empresa_id)
        .eq("telefone", telefone)
        .limit(1)
        .execute()
    )
    return resposta.data[0] if resposta.data else None


def buscar_sessao_whatsapp(empresa_id: str, telefone: str) -> dict | None:
    resposta = (
        exigir_supabase()
        .table("whatsapp_sessoes")
        .select("id,empresa_id,telefone,etapa,dados_temp,feedback_pendente,atualizado_em")
        .eq("empresa_id", empresa_id)
        .eq("telefone", telefone)
        .limit(1)
        .execute()
    )
    return resposta.data[0] if resposta.data else None


def salvar_sessao_whatsapp(
    empresa_id: str,
    telefone: str,
    etapa: str,
    dados_temp: dict | None = None,
    feedback_pendente: str | None = None,
) -> dict:
    client = exigir_supabase()
    atualizacao = {
        "empresa_id": empresa_id,
        "telefone": telefone,
        "etapa": etapa,
        "dados_temp": dados_temp or {},
        "feedback_pendente": feedback_pendente,
        "atualizado_em": datetime.now(timezone.utc).isoformat(),
    }
    sessao = buscar_sessao_whatsapp(empresa_id, telefone)
    if sessao:
        resposta = (
            client
            .table("whatsapp_sessoes")
            .update(atualizacao)
            .eq("id", sessao["id"])
            .execute()
        )
    else:
        resposta = client.table("whatsapp_sessoes").insert(atualizacao).execute()
    return resposta.data[0] if resposta.data else atualizacao


def salvar_cliente_whatsapp(
    empresa_id: str,
    telefone: str,
    nome: str,
    local_atendimento: str,
) -> dict:
    client = exigir_supabase()
    agora = datetime.now(timezone.utc).isoformat()
    cliente = buscar_cliente_whatsapp(empresa_id, telefone)
    dados_cliente = {
        "empresa_id": empresa_id,
        "nome": nome.strip(),
        "telefone": telefone,
        "local_atendimento": local_atendimento.strip(),
        "atualizado_em": agora,
    }
    if cliente:
        resposta = (
            client
            .table("clientes")
            .update(dados_cliente)
            .eq("id", cliente["id"])
            .execute()
        )
    else:
        resposta = (
            client
            .table("clientes")
            .insert({**dados_cliente, "criado_em": agora})
            .execute()
        )
    return resposta.data[0] if resposta.data else {**(cliente or {}), **dados_cliente}


def montar_feedback_com_ia(
    *,
    empresa_id: str,
    telefone: str,
    mensagem: str,
    tipo: str,
    cliente: dict | None,
    data: str | None = None,
    analise_previa: dict | None = None,
    whatsapp_message_id: str | None = None,
    extras: dict | None = None,
    origem: str = "whatsapp",
) -> dict:
    if analise_previa:
        analise = analise_previa
    else:
        try:
            analise = analisar_feedback_ia(mensagem)
        except Exception as erro:
            analise = analisar_feedback_fallback(mensagem, str(erro))
            analise["resumo_ia"] = analise.get("resumo")
            analise["cliente_precisa_retorno"] = False

    dados = {
        "empresa_id": empresa_id,
        "cliente_id": cliente.get("id") if cliente else None,
        "cliente": cliente.get("nome") if cliente else telefone,
        "telefone": telefone,
        "local_atendimento": cliente.get("local_atendimento") if cliente else None,
        "mensagem": mensagem,
        "tipo": tipo or "texto",
        "sentimento": analise["sentimento"],
        "categoria": analise["categoria"],
        "urgencia": analise["urgencia"],
        "resumo": analise.get("resumo") or analise.get("resumo_ia"),
        "resumo_ia": analise.get("resumo_ia") or analise.get("resumo"),
        "resposta_sugerida": analise.get("resposta_sugerida"),
        "cliente_precisa_retorno": analise.get("cliente_precisa_retorno"),
        "ia_modelo": analise.get("ia_modelo"),
        "ia_processado_em": analise.get("ia_processado_em"),
        "ia_erro": analise.get("ia_erro"),
        "origem": origem,
        "data": data or datetime.now(timezone.utc).isoformat(),
    }
    feedback_id = gerar_id_feedback_whatsapp(whatsapp_message_id)
    if feedback_id:
        dados["id"] = feedback_id
    if extras:
        dados.update({chave: valor for chave, valor in extras.items() if valor is not None})
    return dados


def responder_fluxo_whatsapp(
    telefone: str,
    mensagem: str,
    empresa_id: str,
    *,
    modo_demonstracao: bool = False,
) -> dict:
    if not WHATSAPP_SEND_RESPONSES:
        log_insight("Resposta WhatsApp nao encaminhada: WHATSAPP_SEND_RESPONSES=false.")
        return resultado_envio_whatsapp(
            status="desabilitado",
            telefone=normalizar_telefone(telefone),
            modo=WHATSAPP_SEND_MODE,
            categoria="respostas_desabilitadas",
            motivo="Recebimento ativo; respostas externas desabilitadas por configuracao.",
        )
    if not WHATSAPP_AUTO_REPLY:
        log_insight("Resposta WhatsApp nao enviada: WHATSAPP_AUTO_REPLY=false.")
        return resultado_envio_whatsapp(
            status="desabilitado",
            telefone=normalizar_telefone(telefone),
            modo=WHATSAPP_SEND_MODE,
            categoria="resposta_automatica_desabilitada",
            motivo="Resposta automatica desabilitada por configuracao.",
        )
    log_insight(
        "Resposta WhatsApp preparada: "
        f"destinatario={mascarar_telefone(telefone)}, "
        f"modo={WHATSAPP_SEND_MODE}, "
        f"caracteres={len(str(mensagem or ''))}"
    )
    try:
        return enviar_mensagem_whatsapp(
            telefone,
            mensagem,
            empresa_id=empresa_id,
            modo_demonstracao=modo_demonstracao,
        )
    except Exception as erro:
        log_insight(f"Resposta imediata nao enviada: erro interno controlado ({type(erro).__name__}).")
        return resultado_envio_whatsapp(
            status="erro_desconhecido",
            telefone=normalizar_telefone(telefone),
            modo=WHATSAPP_SEND_MODE,
            categoria="erro_interno_envio",
            motivo="Falha interna controlada ao preparar o envio.",
        )


def fluxo_conversacional_whatsapp_habilitado() -> bool:
    return bool(
        WHATSAPP_SEND_RESPONSES
        and WHATSAPP_SEND_ENABLED
        and WHATSAPP_AUTO_REPLY
    )


def processar_mensagem_whatsapp(mensagem: dict) -> dict:
    empresa_id = mensagem.get("empresa_id") or EMPRESA_ID_DEFAULT
    telefone = normalizar_telefone(mensagem.get("telefone"))
    texto = str(mensagem.get("mensagem") or "").strip()
    tipo = mensagem.get("tipo") or "texto"
    whatsapp_message_id = mensagem.get("whatsapp_message_id") or mensagem.get("message_id")
    feedback_id = gerar_id_feedback_whatsapp(whatsapp_message_id)
    analise_previa = None
    extras_feedback = {}
    modo_demonstracao = bool(mensagem.get("modo_demonstracao"))
    origem_feedback = "demonstracao" if modo_demonstracao else "whatsapp"

    if not empresa_id:
        raise HTTPException(
            status_code=500,
            detail="EMPRESA_ID_DEFAULT e obrigatorio para processar conversas do WhatsApp.",
        )
    if not telefone:
        raise HTTPException(status_code=400, detail="Telefone e obrigatorio.")

    if whatsapp_message_id and not marcar_mensagem_whatsapp_em_processamento(whatsapp_message_id):
        log_insight(
            "Mensagem WhatsApp duplicada em processamento ignorada: "
            f"{mascarar_identificador(whatsapp_message_id)}"
        )
        return {
            "telefone": telefone,
            "empresa_id": empresa_id,
            "acao": "duplicada_em_processamento",
            "feedback": None,
        }

    feedback_existente = buscar_feedback_por_id(feedback_id)
    if feedback_existente:
        log_insight(
            "Mensagem WhatsApp duplicada ignorada: "
            f"{mascarar_identificador(whatsapp_message_id)}"
        )
        return {
            "telefone": telefone,
            "empresa_id": empresa_id,
            "acao": "duplicada",
            "feedback": feedback_existente,
        }

    if tipo == "audio":
        try:
            analise_previa = analisar_audio_whatsapp(mensagem)
        except Exception:
            WHATSAPP_MESSAGE_IDS_EM_PROCESSAMENTO.pop(str(whatsapp_message_id or ""), None)
            raise
        texto = str(analise_previa.get("transcricao") or "").strip()
        extras_feedback = {
            "transcricao_audio": texto,
            "whatsapp_media_id": analise_previa.get("whatsapp_media_id"),
            "emocao": analise_previa.get("emocao"),
            "tags": analise_previa.get("tags"),
        }

    if not texto:
        raise HTTPException(status_code=400, detail="Mensagem vazia recebida.")

    if not fluxo_conversacional_whatsapp_habilitado():
        cliente = buscar_cliente_whatsapp(empresa_id, telefone)
        if not cliente:
            cliente = {
                "id": None,
                "nome": "Cliente WhatsApp",
                "telefone": telefone,
                "local_atendimento": None,
            }

        feedback_salvo = salvar_feedback_whatsapp(montar_feedback_com_ia(
            empresa_id=empresa_id,
            telefone=telefone,
            mensagem=texto,
            tipo=tipo,
            cliente=cliente,
            data=mensagem.get("data"),
            analise_previa=analise_previa,
            whatsapp_message_id=whatsapp_message_id,
            extras=extras_feedback,
            origem=origem_feedback,
        ))
        log_insight(
            "Feedback WhatsApp processado e salvo no modo somente recebimento: "
            f"telefone={mascarar_telefone(telefone)}, tipo={tipo}, "
            f"cliente_cadastrado={bool(cliente.get('id'))}."
        )
        envio = resultado_envio_whatsapp(
            status="desabilitado",
            telefone=telefone,
            modo=WHATSAPP_SEND_MODE,
            categoria="respostas_desabilitadas",
            motivo="Recebimento ativo; nenhuma resposta externa foi preparada ou enviada.",
        )
        return {
            "processado": True,
            "telefone": telefone,
            "empresa_id": empresa_id,
            "acao": "feedback_salvo_somente_recebimento",
            "etapa": None,
            "cliente": cliente,
            "feedback": feedback_salvo,
            "feedback_salvo": bool(feedback_salvo),
            "resposta_cliente": None,
            "auto_reply": False,
            "envio_whatsapp": envio,
        }

    texto_e_feedback = mensagem_deve_ser_feedback(texto, tipo)
    sessao = buscar_sessao_whatsapp(empresa_id, telefone)
    etapa = str((sessao or {}).get("etapa") or "novo")
    dados_temp = dict((sessao or {}).get("dados_temp") or {})
    feedback_pendente = (sessao or {}).get("feedback_pendente")
    cliente = buscar_cliente_whatsapp(empresa_id, telefone)
    feedback_salvo = None
    resposta_cliente = None
    acao = "pendente"

    log_insight(
        "Fluxo WhatsApp: "
        f"telefone={mascarar_telefone(telefone)}, "
        f"tipo={tipo}, "
        f"etapa_atual={etapa}, "
        f"cliente_cadastrado={bool(cliente)}, "
        f"mensagem_e_feedback={texto_e_feedback}, "
        f"message_id={mascarar_identificador(whatsapp_message_id)}, "
        f"caracteres={len(texto)}"
    )

    if etapa == "aguardando_nome":
        nome = texto[:180]
        dados_temp["nome"] = nome
        salvar_sessao_whatsapp(
            empresa_id,
            telefone,
            "aguardando_local",
            dados_temp=dados_temp,
            feedback_pendente=feedback_pendente,
        )
        resposta_cliente = (
            f"Obrigado, {nome}. Agora informe sua cidade, bairro ou unidade de atendimento."
        )
        acao = "nome_recebido"

    elif etapa == "aguardando_local":
        nome = str(dados_temp.get("nome") or "").strip()
        local = texto[:180]
        if not nome:
            salvar_sessao_whatsapp(
                empresa_id,
                telefone,
                "aguardando_nome",
                dados_temp=dados_temp,
                feedback_pendente=feedback_pendente,
            )
            resposta_cliente = "Para registrar seu feedback, informe seu nome completo."
            acao = "nome_ausente"
        else:
            cliente = salvar_cliente_whatsapp(empresa_id, telefone, nome, local)
            texto_feedback = str(feedback_pendente or "").strip()
            analise_pendente = dados_temp.get("feedback_pendente_analise") or None
            tipo_feedback = dados_temp.get("feedback_pendente_tipo") or tipo
            data_feedback = dados_temp.get("feedback_pendente_data") or mensagem.get("data")
            whatsapp_message_id_feedback = dados_temp.get("feedback_pendente_message_id") or whatsapp_message_id
            extras_pendentes = dados_temp.get("feedback_pendente_extras") or {}
            if texto_feedback:
                dados_feedback = montar_feedback_com_ia(
                    empresa_id=empresa_id,
                    telefone=telefone,
                    mensagem=texto_feedback,
                    tipo=tipo_feedback,
                    cliente=cliente,
                    data=data_feedback,
                    analise_previa=analise_pendente,
                    whatsapp_message_id=whatsapp_message_id_feedback,
                    extras=extras_pendentes,
                    origem=origem_feedback,
                )
                feedback_salvo = salvar_feedback_whatsapp(dados_feedback)
                salvar_sessao_whatsapp(
                    empresa_id,
                    telefone,
                    "concluido",
                    dados_temp={"cliente_id": cliente.get("id")},
                    feedback_pendente=None,
                )
                resposta_cliente = "Obrigado! Seu feedback foi registrado e sera analisado pela equipe."
                acao = "cliente_criado_feedback_salvo"
            else:
                salvar_sessao_whatsapp(
                    empresa_id,
                    telefone,
                    "aguardando_feedback",
                    dados_temp={"cliente_id": cliente.get("id")},
                    feedback_pendente=None,
                )
                resposta_cliente = "Cadastro concluido. Agora envie seu feedback."
                acao = "cliente_criado_aguardando_feedback"

    elif etapa == "aguardando_feedback":
        cliente = cliente or buscar_cliente_whatsapp(empresa_id, telefone)
        if not cliente:
            salvar_sessao_whatsapp(
                empresa_id,
                telefone,
                "aguardando_nome",
                dados_temp=dados_temp,
                feedback_pendente=texto if texto_e_feedback else None,
            )
            resposta_cliente = "Ola! Para registrar seu feedback, informe seu nome completo."
            acao = "cliente_nao_encontrado"
        else:
            feedback_salvo = salvar_feedback_whatsapp(montar_feedback_com_ia(
                empresa_id=empresa_id,
                telefone=telefone,
                mensagem=texto,
                tipo=tipo,
                cliente=cliente,
                data=mensagem.get("data"),
                analise_previa=analise_previa,
                whatsapp_message_id=whatsapp_message_id,
                extras=extras_feedback,
                origem=origem_feedback,
            ))
            salvar_sessao_whatsapp(
                empresa_id,
                telefone,
                "concluido",
                dados_temp={"cliente_id": cliente.get("id")},
                feedback_pendente=None,
            )
            resposta_cliente = "Obrigado! Seu feedback foi registrado e sera analisado pela equipe."
            acao = "feedback_salvo"

    elif cliente:
        if not texto_e_feedback:
            salvar_sessao_whatsapp(
                empresa_id,
                telefone,
                "aguardando_feedback",
                dados_temp={"cliente_id": cliente.get("id")},
                feedback_pendente=None,
            )
            resposta_cliente = (
                f"Ola, {cliente.get('nome') or 'tudo bem'}! Envie seu feedback por texto "
                "ou audio para que possamos analisar."
            )
            acao = "cliente_existente_feedback_solicitado"
        else:
            feedback_salvo = salvar_feedback_whatsapp(montar_feedback_com_ia(
                empresa_id=empresa_id,
                telefone=telefone,
                mensagem=texto,
                tipo=tipo,
                cliente=cliente,
                data=mensagem.get("data"),
                analise_previa=analise_previa,
                whatsapp_message_id=whatsapp_message_id,
                extras=extras_feedback,
                origem=origem_feedback,
            ))
            salvar_sessao_whatsapp(
                empresa_id,
                telefone,
                "concluido",
                dados_temp={"cliente_id": cliente.get("id")},
                feedback_pendente=None,
            )
            resposta_cliente = "Obrigado! Seu feedback foi registrado e sera analisado pela equipe."
            acao = "feedback_salvo_cliente_existente"

    else:
        dados_temp = {}
        feedback_inicial = texto if texto_e_feedback else None
        if texto_e_feedback:
            dados_temp.update({
                "feedback_pendente_tipo": tipo,
                "feedback_pendente_data": mensagem.get("data"),
                "feedback_pendente_message_id": whatsapp_message_id,
                "feedback_pendente_extras": extras_feedback,
            })
        if texto_e_feedback and analise_previa:
            dados_temp["feedback_pendente_analise"] = analise_previa
        salvar_sessao_whatsapp(
            empresa_id,
            telefone,
            "aguardando_nome",
            dados_temp=dados_temp,
            feedback_pendente=feedback_inicial,
        )
        resposta_cliente = "Ola! Para registrar seu feedback, informe seu nome completo."
        acao = "cadastro_iniciado"

    if feedback_salvo:
        log_insight("Feedback processado e salvo com sucesso.")
    envio = (
        responder_fluxo_whatsapp(
            telefone,
            resposta_cliente,
            empresa_id,
            modo_demonstracao=modo_demonstracao,
        )
        if resposta_cliente
        else resultado_envio_whatsapp(
            status="desabilitado",
            telefone=telefone,
            modo=WHATSAPP_SEND_MODE,
            categoria="sem_resposta_preparada",
            motivo="O fluxo nao preparou resposta externa para esta mensagem.",
        )
    )
    return {
        "processado": True,
        "telefone": telefone,
        "empresa_id": empresa_id,
        "acao": acao,
        "etapa": (buscar_sessao_whatsapp(empresa_id, telefone) or {}).get("etapa"),
        "cliente": cliente,
        "feedback": feedback_salvo,
        "feedback_salvo": bool(feedback_salvo),
        "resposta_cliente": resposta_cliente,
        "auto_reply": bool(envio.get("enviado") or envio.get("status") == "simulado"),
        "envio_whatsapp": envio,
    }


@app.get("/")
def home():
    return {
        "status": "Backend funcionando",
        "fonte_feedbacks": "feedbacks",
        "autenticacao": "Supabase Auth via backend",
        "webhook": "/webhook/whatsapp",
    }


@app.get("/health")
def health():
    try:
        porta = int(os.getenv("PORT", "8010"))
    except ValueError:
        porta = 8010
    return {"ok": True, "porta": porta}


@app.get("/debug/env-whatsapp")
def debug_env_whatsapp():
    exigir_rotas_debug()
    return {
        "WHATSAPP_ACCESS_TOKEN": status_env("WHATSAPP_ACCESS_TOKEN"),
        "WHATSAPP_PHONE_NUMBER_ID": status_env("WHATSAPP_PHONE_NUMBER_ID"),
        "WHATSAPP_PHONE_ID": status_env("WHATSAPP_PHONE_ID"),
        "WHATSAPP_BUSINESS_ACCOUNT_ID": status_env("WHATSAPP_BUSINESS_ACCOUNT_ID"),
        "WHATSAPP_API_VERSION": WHATSAPP_API_VERSION,
        "WHATSAPP_VERIFY_TOKEN": status_env("WHATSAPP_VERIFY_TOKEN"),
        "WHATSAPP_SEND_MODE": WHATSAPP_SEND_MODE,
        "WHATSAPP_SEND_ENABLED": WHATSAPP_SEND_ENABLED,
        "WHATSAPP_SEND_RESPONSES": WHATSAPP_SEND_RESPONSES,
        "WHATSAPP_AUTO_REPLY": WHATSAPP_AUTO_REPLY,
        "WHATSAPP_VERIFY_SIGNATURE": WHATSAPP_VERIFY_SIGNATURE,
        "META_APP_SECRET": status_env("META_APP_SECRET"),
    }


@app.post("/cadastro")
def solicitar_cadastro(payload: CadastroPayload):
    return processar_solicitacao_codigo(payload, reenvio=False)


@app.post("/cadastro/reenviar")
def reenviar_codigo_cadastro(payload: CadastroPayload):
    return processar_solicitacao_codigo(payload, reenvio=True)


def processar_solicitacao_codigo(
    payload: CadastroPayload,
    *,
    reenvio: bool,
):
    inicio_total = time.perf_counter()
    email_mascarado = mascarar_email(payload.email)
    log_insight(
        "cadastro_funcionario inicio "
        f"operacao={'reenviar' if reenvio else 'solicitar'} "
        f"destinatario={email_mascarado}"
    )
    try:
        dados, _empresa = validar_dados_cadastro(payload)
        exigir_supabase_admin()
        with bloquear_cadastro(dados["email"]):
            modo_envio = emitir_codigo_cadastro(dados)
    except HTTPException as erro:
        log_insight(
            "cadastro_funcionario falhou "
            f"operacao={'reenviar' if reenvio else 'solicitar'} "
            f"status={erro.status_code} duracao_total_ms={duracao_ms(inicio_total)}"
        )
        raise
    except Exception as erro:
        log_insight(
            "cadastro_funcionario falhou "
            f"operacao={'reenviar' if reenvio else 'solicitar'} "
            f"status=500 tipo={type(erro).__name__} "
            f"duracao_total_ms={duracao_ms(inicio_total)}"
        )
        raise HTTPException(
            status_code=500,
            detail="Nao foi possivel processar o envio do codigo. Tente novamente.",
        ) from erro

    resposta = {
        "mensagem": "Codigo enviado para o e-mail informado.",
        "requer_confirmacao_email": True,
        "email": dados["email"],
        "expira_em_minutos": CADASTRO_CODIGO_MINUTOS,
        "modo_envio": modo_envio,
    }
    log_insight(
        "cadastro_funcionario concluido "
        f"operacao={'reenviar' if reenvio else 'solicitar'} "
        f"duracao_total_ms={duracao_ms(inicio_total)}"
    )
    return resposta


@app.post("/teste-email")
def teste_email(payload: TesteEmailPayload):
    exigir_rotas_debug()
    email = normalizar_email(payload.email)
    if not email_tem_formato_valido(email):
        raise HTTPException(status_code=400, detail="Informe um e-mail valido.")

    enviar_codigo_email(email, "123456")
    return {
        "ok": True,
        "mensagem": "E-mail de teste enviado com sucesso.",
    }


@app.post("/cadastro/confirmar")
def confirmar_cadastro(payload: ConfirmarCadastroPayload):
    inicio_total = time.perf_counter()
    log_insight(
        "cadastro_funcionario inicio operacao=confirmar "
        f"destinatario={mascarar_email(payload.email)}"
    )
    try:
        dados, empresa = validar_dados_cadastro(
            payload,
            verificar_funcionario=False,
        )
        codigo = re.sub(r"\D", "", payload.codigo)
        if len(codigo) != 6:
            raise HTTPException(status_code=400, detail="Codigo invalido.")

        with bloquear_cadastro(dados["email"]):
            inicio = time.perf_counter()
            registros = buscar_codigos_confirmacao(dados["email"])
            codigo_recebido_hash = hash_codigo(dados["email"], codigo)
            registro_codigo = next(
                (
                    registro
                    for registro in registros
                    if hmac.compare_digest(
                        str(registro.get("codigo_hash") or ""),
                        codigo_recebido_hash,
                    )
                ),
                None,
            )
            log_cadastro("consultar_codigo", inicio)
            if not registro_codigo:
                raise HTTPException(status_code=400, detail="Codigo invalido.")
            if registro_codigo.get("usado"):
                raise HTTPException(status_code=409, detail="Este codigo ja foi utilizado.")

            expira_em = datetime.fromisoformat(
                str(registro_codigo["expira_em"]).replace("Z", "+00:00")
            )
            if expira_em.tzinfo is None:
                expira_em = expira_em.replace(tzinfo=timezone.utc)
            if expira_em <= datetime.now(timezone.utc):
                raise HTTPException(
                    status_code=400,
                    detail="Codigo expirado. Solicite um novo codigo.",
                )

            inicio = time.perf_counter()
            try:
                funcionario_existente = buscar_funcionario(None, dados["email"])
            except Exception as erro:
                raise HTTPException(
                    status_code=500,
                    detail="Nao foi possivel consultar o cadastro do funcionario.",
                ) from erro
            log_cadastro("consultar_funcionario_confirmacao", inicio)
            if funcionario_existente:
                if str(funcionario_existente.get("empresa_id")) != str(empresa["id"]):
                    raise HTTPException(
                        status_code=409,
                        detail="Este e-mail ja esta vinculado a outra empresa.",
                    )
                funcionario_salvo = funcionario_existente
            else:
                user, criado_agora = preparar_usuario_auth_cadastro(dados, empresa)
                funcionario = {
                    "id": str(user.id),
                    "empresa_id": str(empresa["id"]),
                    "nome": dados["nome"],
                    "email": dados["email"],
                    "cargo": dados["cargo"],
                }
                inicio = time.perf_counter()
                funcionario_salvo = criar_registro_funcionario(
                    user,
                    funcionario,
                    remover_auth_em_falha=criado_agora,
                )
                log_cadastro("salvar_funcionario", inicio, resultado="sucesso")

            inicio = time.perf_counter()
            try:
                marcar_codigo_usado(str(registro_codigo["id"]))
            except Exception as erro:
                log_cadastro("marcar_codigo_usado", inicio, resultado="falha")
                raise HTTPException(
                    status_code=503,
                    detail=(
                        "O funcionario foi vinculado, mas a confirmacao final nao foi "
                        "registrada. Tente confirmar novamente."
                    ),
                ) from erro
            log_cadastro("marcar_codigo_usado", inicio, resultado="sucesso")
    except HTTPException as erro:
        log_insight(
            "cadastro_funcionario falhou operacao=confirmar "
            f"status={erro.status_code} duracao_total_ms={duracao_ms(inicio_total)}"
        )
        raise
    except Exception as erro:
        log_insight(
            "cadastro_funcionario falhou operacao=confirmar "
            f"status=500 tipo={type(erro).__name__} "
            f"duracao_total_ms={duracao_ms(inicio_total)}"
        )
        raise HTTPException(
            status_code=500,
            detail="Nao foi possivel concluir a confirmacao. Tente novamente.",
        ) from erro

    resposta = {
        "mensagem": "Cadastro confirmado com sucesso. Agora faca login.",
        "funcionario": funcionario_salvo,
        "empresa": {
            "id": empresa["id"],
            "nome": empresa["nome"],
            "cnpj": empresa["cnpj"],
            "status": empresa["status"],
        },
    }
    log_insight(
        "cadastro_funcionario concluido operacao=confirmar "
        f"duracao_total_ms={duracao_ms(inicio_total)}"
    )
    return resposta


def enviar_link_recuperacao_supabase(email: str) -> None:
    auth = criar_cliente_auth().auth
    metodo = getattr(auth, "reset_password_for_email", None)
    if not callable(metodo):
        metodo = getattr(auth, "reset_password_email", None)
    if not callable(metodo):
        raise RuntimeError("Cliente Supabase Auth sem suporte a recuperacao de senha.")
    metodo(email, {"redirect_to": RECUPERACAO_SENHA_REDIRECT_URL})


@app.post("/auth/recuperar-senha")
def solicitar_recuperacao_senha(payload: SolicitarRecuperacaoSenhaPayload):
    email = normalizar_email(payload.email)
    if not email_tem_formato_valido(email):
        raise HTTPException(status_code=400, detail="Informe um e-mail valido.")

    try:
        enviar_link_recuperacao_supabase(email)
    except Exception as erro:
        if not erro_auth_usuario_inexistente(erro):
            texto = str(erro).lower()
            if "rate limit" in texto or "too many" in texto:
                raise HTTPException(
                    status_code=429,
                    detail="Muitas solicitacoes. Aguarde alguns minutos e tente novamente.",
                ) from erro
            raise HTTPException(
                status_code=503,
                detail="Nao foi possivel solicitar a recuperacao agora. Tente novamente em instantes.",
            ) from erro

    return {"mensagem": MENSAGEM_RECUPERACAO_NEUTRA}


@app.post("/auth/redefinir-senha")
def redefinir_senha(payload: RedefinirSenhaPayload):
    nova_senha = payload.nova_senha
    confirmar_senha = payload.confirmar_senha
    access_token = str(payload.access_token or "").strip()
    refresh_token = str(payload.refresh_token or "").strip()
    tipo = str(payload.tipo or "").strip().lower()

    if len(nova_senha) < 8:
        raise HTTPException(
            status_code=400,
            detail="A nova senha precisa ter pelo menos 8 caracteres.",
        )
    if nova_senha != confirmar_senha:
        raise HTTPException(status_code=400, detail="As senhas informadas nao coincidem.")
    if tipo != "recovery" or not access_token or not refresh_token:
        raise HTTPException(
            status_code=400,
            detail="Sessao de recuperacao ausente. Solicite um novo link.",
        )

    cliente_auth = criar_cliente_auth()
    sessao_estabelecida = False
    try:
        resposta_sessao = cliente_auth.auth.set_session(access_token, refresh_token)
        if not resposta_sessao or not resposta_sessao.user or not resposta_sessao.session:
            raise RuntimeError("Recovery session missing")
        sessao_estabelecida = True

        resposta_atualizacao = cliente_auth.auth.update_user({"password": nova_senha})
        if not resposta_atualizacao or not resposta_atualizacao.user:
            raise RuntimeError("Password update failed")
    except HTTPException:
        raise
    except Exception as erro:
        status_code, detalhe = mensagem_erro_redefinicao(erro)
        raise HTTPException(status_code=status_code, detail=detalhe) from erro
    finally:
        if sessao_estabelecida:
            try:
                cliente_auth.auth.sign_out()
            except Exception:
                pass

    return {
        "mensagem": "Senha atualizada com sucesso. Faca login com a nova senha.",
        "redirecionar_para": f"{FRONTEND_PUBLIC_URL}/index.html#login",
    }


@app.post("/login")
def login(payload: LoginPayload):
    email = normalizar_email(payload.email)
    senha = payload.senha
    if not email or not senha:
        raise HTTPException(status_code=400, detail="Informe e-mail e senha.")

    try:
        resposta_auth = criar_cliente_auth().auth.sign_in_with_password({
            "email": email,
            "password": senha,
        })
    except Exception as erro:
        raise HTTPException(
            status_code=401,
            detail=mensagem_erro_auth(erro, "login"),
        ) from erro

    if not resposta_auth.user or not resposta_auth.session:
        raise HTTPException(status_code=401, detail="E-mail ou senha invalidos.")

    dados = montar_usuario_logado(resposta_auth.user)
    return {
        "mensagem": "Login realizado com sucesso.",
        "sessao": dados_sessao(resposta_auth.session),
        **dados,
    }


@app.post("/refresh")
def renovar_sessao(payload: RefreshPayload):
    if not payload.refresh_token.strip():
        raise HTTPException(status_code=400, detail="Refresh token ausente.")

    try:
        resposta_auth = criar_cliente_auth().auth.refresh_session(payload.refresh_token)
    except Exception as erro:
        raise HTTPException(
            status_code=401,
            detail="Nao foi possivel renovar a sessao. Faca login novamente.",
        ) from erro

    if not resposta_auth.user or not resposta_auth.session:
        raise HTTPException(
            status_code=401,
            detail="Nao foi possivel renovar a sessao. Faca login novamente.",
        )

    dados = montar_usuario_logado(resposta_auth.user)
    return {
        "sessao": dados_sessao(resposta_auth.session),
        **dados,
    }


@app.get("/me")
def obter_usuario_atual(dados: dict = Depends(usuario_autenticado)):
    return {
        "funcionario": dados["funcionario"],
        "empresa": dados["empresa"],
    }


@app.post("/ia/testar")
def testar_ia(payload: TestarIaPayload):
    exigir_rotas_debug()
    if not payload.mensagem.strip():
        raise HTTPException(status_code=400, detail="Mensagem e obrigatoria.")
    analise = analisar_feedback_com_ia(payload.mensagem)
    return {
        "sentimento": analise["sentimento"],
        "categoria": analise["categoria"],
        "urgencia": analise["urgencia"],
        "resumo": analise["resumo"],
        "resposta_sugerida": analise["resposta_sugerida"],
        "ia_modelo": analise.get("ia_modelo"),
        "ia_erro": analise.get("ia_erro"),
    }


@app.post("/teste/audio")
async def testar_audio(file: UploadFile = File(...)):
    exigir_rotas_debug()

    mime_type = file.content_type or "application/octet-stream"
    if not mime_audio_suportado(mime_type):
        raise HTTPException(status_code=415, detail="MIME type nao suportado para audio.")

    audio = await file.read()
    limite_bytes = int(MAX_WHATSAPP_AUDIO_MB * 1024 * 1024)
    if not audio:
        raise HTTPException(status_code=400, detail="Audio vazio.")
    if len(audio) > limite_bytes:
        raise HTTPException(status_code=413, detail=f"Arquivo acima do limite de {MAX_WHATSAPP_AUDIO_MB:g} MB.")

    try:
        analise = analisar_audio_feedback_ia(audio, mime_type, nome_arquivo=file.filename)
    except GeminiAudioError as erro:
        raise HTTPException(status_code=502, detail=str(erro)) from erro

    return {
        "transcricao": analise["transcricao"],
        "sentimento": analise["sentimento"],
        "categoria": analise["categoria"],
        "resumo": analise["resumo"],
        "tags": analise.get("tags") or [],
        "emocao": analise.get("emocao"),
        "confianca": analise.get("confianca"),
        "ia_modelo": analise.get("ia_modelo"),
    }


@app.post("/whatsapp/simular-conversa")
def simular_conversa_whatsapp(payload: SimularConversaPayload):
    exigir_rotas_debug()
    resultado = processar_mensagem_whatsapp({
        "empresa_id": EMPRESA_ID_DEFAULT,
        "cliente": payload.nome_contato or payload.telefone,
        "telefone": payload.telefone,
        "mensagem": payload.mensagem,
        "tipo": "text",
        "origem": "demonstracao",
        "modo_demonstracao": True,
        "data": datetime.now(timezone.utc).isoformat(),
    })
    return {
        "ok": True,
        "mensagem": "Modo de demonstracao: fluxo preparado para integracao com WhatsApp. Resposta externa nao enviada.",
        **resultado,
    }


@app.post("/whatsapp/enviar")
def enviar_whatsapp_manual(
    payload: EnviarWhatsAppPayload,
    dados: dict = Depends(usuario_autenticado),
):
    resultado = enviar_mensagem_whatsapp(
        payload.telefone,
        payload.mensagem,
        empresa_id=dados["funcionario"]["empresa_id"],
    )
    mensagens_status = {
        "enviado": "Mensagem enviada e registrada.",
        "simulado": "Envio simulado; nenhuma mensagem externa foi enviada.",
        "desabilitado": "Envio externo desabilitado; mensagem nao enviada.",
        "bloqueado_meta": "Mensagem nao enviada: conta comercial bloqueada pela Meta.",
        "falha_temporaria": "Mensagem nao enviada por falha temporaria da Meta.",
        "erro_configuracao": "Mensagem nao enviada por erro de configuracao da Meta.",
        "erro_desconhecido": "Mensagem nao enviada devido a uma falha da Meta.",
    }
    return {
        "mensagem": mensagens_status.get(resultado["status"], "Mensagem nao enviada."),
        **resultado,
    }


@app.post("/whatsapp/programar")
def programar_whatsapp(
    payload: ProgramarWhatsAppPayload,
    dados: dict = Depends(usuario_autenticado),
):
    telefone = re.sub(r"\D", "", payload.telefone or "")
    mensagem = str(payload.mensagem or "").strip()
    tipo = str(payload.tipo or "texto").strip().lower() or "texto"

    if not telefone:
        raise HTTPException(status_code=400, detail="Telefone e obrigatorio.")
    if tipo == "texto" and not mensagem:
        raise HTTPException(status_code=400, detail="Mensagem e obrigatoria para tipo texto.")
    try:
        agendada_para = datetime.fromisoformat(
            payload.agendada_para.replace("Z", "+00:00")
        )
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail="agendada_para deve estar em formato ISO, ex.: 2026-07-01T15:30:00Z.",
        ) from exc

    registro = {
        "empresa_id": dados["funcionario"]["empresa_id"] or EMPRESA_ID_DEFAULT,
        "telefone": telefone,
        "mensagem": mensagem or None,
        "template_nome": payload.template_nome,
        "template_linguagem": payload.template_linguagem or "pt_BR",
        "template_parametros": payload.template_parametros,
        "tipo": tipo,
        "status": "pendente",
        "agendada_para": agendada_para.isoformat(),
    }
    resposta = (
        exigir_supabase()
        .table("mensagens_programadas")
        .insert({k: v for k, v in registro.items() if v is not None})
        .execute()
    )
    return {
        "mensagem": "Mensagem programada com sucesso.",
        "dados": resposta.data[0] if resposta.data else registro,
    }


@app.get("/whatsapp/programadas")
def listar_whatsapp_programadas(
    status: str | None = None,
    limite: int = 100,
    dados: dict = Depends(usuario_autenticado),
):
    limite_seguro = max(1, min(limite, 500))
    consulta = (
        exigir_supabase()
        .table("mensagens_programadas")
        .select("*")
        .eq("empresa_id", dados["funcionario"]["empresa_id"])
        .order("agendada_para", desc=False)
        .limit(limite_seguro)
    )
    if status:
        consulta = consulta.eq("status", status)
    resposta = consulta.execute()
    return resposta.data or []


@app.post("/whatsapp/processar-programadas")
def processar_whatsapp_programadas(
    dados: dict = Depends(usuario_autenticado),
):
    agora = datetime.now(timezone.utc).isoformat()
    empresa_id = dados["funcionario"]["empresa_id"]
    resposta = (
        exigir_supabase()
        .table("mensagens_programadas")
        .select("*")
        .eq("empresa_id", empresa_id)
        .eq("status", "pendente")
        .lte("agendada_para", agora)
        .order("agendada_para", desc=False)
        .limit(50)
        .execute()
    )
    registros = resposta.data or []
    processadas = []

    for item in registros:
        tentativas = int(item.get("tentativas") or 0)
        try:
            if (item.get("tipo") or "texto") != "texto":
                raise RuntimeError(
                    "Envio real de templates ainda nao foi implementado no prototipo."
                )
            resultado = enviar_mensagem_whatsapp(
                item.get("telefone"),
                item.get("mensagem"),
                empresa_id=empresa_id,
            )
            if resultado["enviado"]:
                atualizacao = {
                    "status": "enviada",
                    "enviada_em": datetime.now(timezone.utc).isoformat(),
                    "tentativas": tentativas + 1,
                    "erro": None,
                }
                status_programacao = "enviada"
            else:
                nova_tentativa = tentativas + (1 if resultado["temporario"] else 0)
                status_programacao = (
                    "pendente"
                    if resultado["temporario"] and nova_tentativa < 3
                    else "erro"
                )
                atualizacao = {
                    "status": status_programacao,
                    "tentativas": nova_tentativa,
                    "erro": (
                        f"{resultado['categoria']}: "
                        f"{resultado.get('codigo') or 'sem_codigo'}"
                    ),
                }
            processadas.append({
                "id": item.get("id"),
                "status": status_programacao,
                "envio": resultado,
            })
        except Exception as exc:
            detalhe = getattr(exc, "detail", None) or str(exc)
            atualizacao = {
                "status": "erro" if tentativas + 1 >= 3 else "pendente",
                "tentativas": tentativas + 1,
                "erro": str(detalhe),
            }
            processadas.append({
                "id": item.get("id"),
                "status": atualizacao["status"],
                "erro": str(detalhe),
            })

        (
            exigir_supabase()
            .table("mensagens_programadas")
            .update(atualizacao)
            .eq("id", item.get("id"))
            .execute()
        )

    return {
        "mensagem": "Processamento concluido.",
        "encontradas": len(registros),
        "processadas": processadas,
    }


@app.get("/webhook/whatsapp")
async def verificar_webhook(request: Request):
    params = request.query_params
    mode = params.get("hub.mode")
    token = params.get("hub.verify_token")
    challenge = params.get("hub.challenge")
    token_confere = hmac.compare_digest(token or "", WHATSAPP_VERIFY_TOKEN or "")

    log_insight(
        "GET /webhook/whatsapp recebido: "
        f"mode={mode!r}, "
        f"verify_token={mascarar_valor(token)}, "
        f"bate_com_env={token_confere}, "
        f"challenge={'presente' if challenge else 'ausente'}"
    )

    if mode == "subscribe" and token_confere and challenge:
        log_insight("Verificacao do webhook aprovada. Retornando hub.challenge.")
        return PlainTextResponse(challenge)

    log_insight("Verificacao do webhook recusada: mode/token/challenge invalido.")
    raise HTTPException(status_code=403, detail="Token de verificacao invalido")


def validar_assinatura_webhook_meta(corpo: bytes, assinatura: str | None) -> None:
    """Valida X-Hub-Signature-256 sem impedir a inicializacao local."""
    if not WHATSAPP_VERIFY_SIGNATURE:
        return
    if not META_APP_SECRET:
        log_insight("Assinatura Meta nao validada: META_APP_SECRET ausente.")
        raise HTTPException(
            status_code=503,
            detail="Validacao do webhook indisponivel por configuracao.",
        )

    assinatura_recebida = str(assinatura or "").strip().lower()
    assinatura_esperada = "sha256=" + hmac.new(
        META_APP_SECRET.encode("utf-8"),
        corpo,
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(assinatura_recebida, assinatura_esperada):
        log_insight("Webhook WhatsApp rejeitado: assinatura Meta invalida.")
        raise HTTPException(status_code=403, detail="Assinatura do webhook invalida.")


def processar_mensagens_webhook_whatsapp(mensagens: list[dict]) -> None:
    processadas = []

    for mensagem in mensagens:
        try:
            resultado = processar_mensagem_whatsapp(mensagem)
            processadas.append(resultado)
            if mensagem.get("tipo") == "audio" and resultado.get("feedback"):
                log_insight("[WHATSAPP AUDIO] Feedback salvo")
        except Exception as erro:
            log_insight(
                "Erro ao processar mensagem WhatsApp "
                f"de {mascarar_telefone(mensagem.get('telefone'))}: "
                f"{type(erro).__name__}"
            )

    log_insight(
        "Processamento do webhook WhatsApp finalizado: "
        f"mensagens_recebidas={len(mensagens)}, "
        f"mensagens_processadas={len(processadas)}"
    )


def extrair_status_whatsapp(payload: dict) -> list[dict]:
    status_extraidos = []

    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            for status in value.get("statuses", []):
                status_extraidos.append({
                    "message_id": status.get("id"),
                    "status": status.get("status"),
                    "timestamp": status.get("timestamp"),
                    "recipient_id": status.get("recipient_id"),
                    "conversation_id": (
                        status.get("conversation", {}) or {}
                    ).get("id"),
                    "pricing": status.get("pricing"),
                    "errors": status.get("errors") or [],
                })

    return status_extraidos


@app.post("/webhook/whatsapp")
async def receber_mensagem_whatsapp(
    request: Request,
    background_tasks: BackgroundTasks,
):
    log_insight("POST /webhook/whatsapp chegou.")

    try:
        body = await request.body()
        validar_assinatura_webhook_meta(
            body,
            request.headers.get("X-Hub-Signature-256"),
        )
        payload = json.loads(body.decode("utf-8") or "{}")
    except HTTPException:
        raise
    except Exception as erro:
        log_insight(
            "Erro ao ler JSON do webhook WhatsApp: "
            f"{type(erro).__name__}"
        )
        return {"ok": True}

    log_insight(
        "JSON recebido no webhook WhatsApp: "
        f"bytes={len(body)}, "
        f"entry={len((payload.get('entry') if isinstance(payload, dict) else []) or [])}"
    )

    try:
        mensagens = extrair_mensagens_whatsapp(payload)
    except Exception as erro:
        log_insight(
            "Erro ao extrair mensagens do payload WhatsApp: "
            f"{type(erro).__name__}"
        )
        return {"ok": True}

    try:
        status_entrega = extrair_status_whatsapp(payload)
    except Exception as erro:
        log_insight(
            "Erro ao extrair status do payload WhatsApp: "
            f"{type(erro).__name__}"
        )
        status_entrega = []

    if not mensagens and not status_entrega:
        log_insight("Webhook WhatsApp recebido sem mensagens ou status para processar.")

    for mensagem in mensagens:
        log_insight(
            "Mensagem WhatsApp extraida: "
            f"remetente={mascarar_telefone(mensagem.get('telefone'))}, "
            f"tipo={mensagem.get('tipo')!r}, "
            "message_id="
            f"{mascarar_identificador(mensagem.get('whatsapp_message_id'))}"
        )

    for item in status_entrega:
        erros = item.get("errors") or []
        codigos_erro = [
            str(erro.get("code"))
            for erro in erros
            if isinstance(erro, dict) and erro.get("code") is not None
        ]
        log_insight(
            "Status WhatsApp recebido: "
            f"message_id={mascarar_identificador(item.get('message_id'))}, "
            f"status={item.get('status')!r}, "
            f"recipient_id={mascarar_telefone(item.get('recipient_id'))}, "
            "conversation_id="
            f"{mascarar_identificador(item.get('conversation_id'))}, "
            f"error_count={len(erros)}, error_codes={codigos_erro}"
        )

    if mensagens:
        background_tasks.add_task(processar_mensagens_webhook_whatsapp, mensagens)

    log_insight("POST /webhook/whatsapp respondendo 200 para a Meta.")
    return {"ok": True}


@app.get("/feedbacks")
def listar_feedbacks(
    limite: int = 100,
    dados: dict = Depends(usuario_autenticado),
):
    client = exigir_supabase()
    limite_seguro = max(1, min(limite, 500))
    empresa_id = dados["funcionario"]["empresa_id"]
    colunas_base = (
        "id,empresa_id,cliente_id,cliente,telefone,local_atendimento,mensagem,"
        "tipo,sentimento,categoria,urgencia,resumo,resposta_sugerida,ia_modelo,"
        "ia_processado_em,ia_erro,origem,data"
    )
    colunas_completas = (
        f"{colunas_base},resumo_ia,cliente_precisa_retorno,transcricao_audio,"
        "whatsapp_media_id,emocao,tags"
    )

    def consultar(colunas: str):
        return (
            client
            .table("feedbacks")
            .select(colunas)
            .eq("empresa_id", empresa_id)
            .order("data", desc=True)
            .limit(limite_seguro)
            .execute()
        )

    try:
        resposta = consultar(colunas_completas)
    except Exception as erro:
        if not erro_indica_coluna_feedback_opcional(erro):
            raise
        resposta = consultar(colunas_base)
    return resposta.data or []


@app.post("/feedback")
def salvar_feedback_manual(
    feedback: FeedbackPayload,
    dados: dict = Depends(usuario_autenticado),
):
    if isinstance(feedback, BaseModel):
        feedback = feedback.model_dump(exclude_none=True)
    mensagem = str(feedback.get("mensagem") or "").strip()
    if not mensagem:
        raise HTTPException(status_code=400, detail="Mensagem e obrigatoria")

    dados_feedback = {
        "empresa_id": dados["funcionario"]["empresa_id"],
        "cliente": feedback.get("cliente") or feedback.get("nome") or "Cliente",
        "telefone": feedback.get("telefone") or feedback.get("telefone_cliente"),
        "mensagem": mensagem,
        "tipo": feedback.get("tipo") or "texto",
        "origem": feedback.get("origem") or "formulario",
        "data": feedback.get("data") or datetime.now(timezone.utc).isoformat(),
    }
    try:
        analise = analisar_feedback_ia(mensagem)
    except Exception as erro:
        analise = analisar_feedback_fallback(mensagem, str(erro))
        analise["resumo_ia"] = analise.get("resumo")
        analise["cliente_precisa_retorno"] = False
    dados_feedback.update({
        "sentimento": feedback.get("sentimento") or analise.get("sentimento") or "neutro",
        "categoria": feedback.get("categoria") or analise.get("categoria"),
        "urgencia": feedback.get("urgencia") or analise.get("urgencia"),
        "resumo": feedback.get("resumo") or analise.get("resumo") or analise.get("resumo_ia"),
        "resumo_ia": feedback.get("resumo_ia") or analise.get("resumo_ia") or analise.get("resumo"),
        "resposta_sugerida": feedback.get("resposta_sugerida") or analise.get("resposta_sugerida"),
        "cliente_precisa_retorno": (
            feedback.get("cliente_precisa_retorno")
            if "cliente_precisa_retorno" in feedback
            else analise.get("cliente_precisa_retorno")
        ),
        "ia_modelo": analise.get("ia_modelo"),
        "ia_processado_em": analise.get("ia_processado_em"),
        "ia_erro": analise.get("ia_erro"),
    })
    dados_salvos = inserir_feedback(dados_feedback)

    return {
        "ok": True,
        "mensagem": "Feedback recebido e analisado com IA.",
        "analise": analise,
        "dados_salvos": dados_salvos,
    }


def extrair_mensagens_whatsapp(payload: dict) -> list[dict]:
    mensagens_extraidas = []

    if not isinstance(payload, dict):
        return mensagens_extraidas

    for entry in payload.get("entry", []) or []:
        for change in entry.get("changes", []):
            value = change.get("value", {})
            metadata = value.get("metadata") or {}
            numero_empresa = normalizar_telefone(metadata.get("display_phone_number"))
            contatos = value.get("contacts", [])
            nomes_por_telefone = {
                contato.get("wa_id"): contato.get("profile", {}).get("name")
                for contato in contatos
            }

            for message in value.get("messages", []):
                telefone = message.get("from")
                telefone_normalizado = normalizar_telefone(telefone)
                if (
                    message.get("from_me")
                    or (numero_empresa and telefone_normalizado == numero_empresa)
                    or (WHATSAPP_PHONE_NUMBER_ID and telefone_normalizado == WHATSAPP_PHONE_NUMBER_ID)
                ):
                    log_insight(
                        "Mensagem WhatsApp ignorada por parecer enviada pelo proprio sistema: "
                        f"message_id={mascarar_identificador(message.get('id'))}"
                    )
                    continue
                tipo = message.get("type") or "desconhecido"
                texto = extrair_texto_mensagem(message, tipo)

                if tipo != "audio" and not texto:
                    continue

                dados_mensagem = {
                    "empresa_id": EMPRESA_ID_DEFAULT,
                    "cliente": nomes_por_telefone.get(telefone) or telefone or "Cliente",
                    "telefone": telefone,
                    "mensagem": texto or "[Audio recebido]",
                    "tipo": tipo,
                    "origem": "whatsapp",
                    "data": converter_timestamp_whatsapp(message.get("timestamp")),
                    "whatsapp_message_id": message.get("id"),
                }
                if tipo == "audio":
                    audio = message.get("audio") or {}
                    dados_mensagem.update({
                        "media_id": audio.get("id"),
                        "mime_type": audio.get("mime_type"),
                        "sha256": audio.get("sha256"),
                        "voice": audio.get("voice"),
                    })
                mensagens_extraidas.append(dados_mensagem)

    return mensagens_extraidas


def extrair_texto_mensagem(message: dict, tipo: str) -> str:
    if tipo == "text":
        return str(message.get("text", {}).get("body") or "").strip()

    rotulos = {
        "audio": "[Audio recebido]",
        "image": "[Imagem recebida]",
        "document": "[Documento recebido]",
        "video": "[Video recebido]",
        "sticker": "[Figurinha recebida]",
        "location": "[Localizacao recebida]",
        "contacts": "[Contato recebido]",
        "button": message.get("button", {}).get("text") or "[Botao recebido]",
        "interactive": "[Mensagem interativa recebida]",
    }
    return rotulos.get(tipo, f"[Mensagem recebida do tipo: {tipo}]")


def converter_timestamp_whatsapp(timestamp: str | None) -> str:
    try:
        return datetime.fromtimestamp(int(timestamp), tz=timezone.utc).isoformat()
    except (TypeError, ValueError):
        return datetime.now(timezone.utc).isoformat()


def analisar_sentimento(texto: str) -> str:
    texto_normalizado = str(texto or "").lower()

    palavras_negativas = [
        "ruim", "pessimo", "horrivel", "demorou", "demora",
        "reclamacao", "problema", "insatisfeito", "insatisfeita",
        "nao gostei", "lento", "falha", "erro", "cancelar",
    ]
    palavras_positivas = [
        "bom", "otimo", "excelente", "gostei", "rapido",
        "satisfeito", "satisfeita", "perfeito", "obrigado",
        "obrigada", "parabens", "recomendo",
    ]

    if any(palavra in texto_normalizado for palavra in palavras_negativas):
        return "negativo"
    if any(palavra in texto_normalizado for palavra in palavras_positivas):
        return "positivo"
    return "neutro"


def salvar_feedback_whatsapp(mensagem: dict) -> dict:
    if not mensagem.get("mensagem"):
        raise HTTPException(status_code=400, detail="Mensagem vazia recebida")

    try:
        salvos = inserir_feedback(mensagem)
        return salvos[0] if salvos else mensagem
    except Exception as erro:
        texto = str(erro).lower()
        if "duplicate" in texto or "duplic" in texto or "23505" in texto:
            existente = buscar_feedback_por_id(mensagem.get("id"))
            if existente:
                return existente
        raise


CAMPOS_FEEDBACK_NOVOS_IA = {
    "resumo_ia",
    "cliente_precisa_retorno",
    "transcricao_audio",
    "whatsapp_media_id",
    "emocao",
    "tags",
}
CAMPOS_FEEDBACK_OPCIONAIS_IA = {
    "categoria",
    "urgencia",
    "resumo",
    "resumo_ia",
    "resposta_sugerida",
    "cliente_precisa_retorno",
    "ia_modelo",
    "ia_processado_em",
    "ia_erro",
    "transcricao_audio",
    "whatsapp_media_id",
    "emocao",
    "tags",
}


def erro_indica_coluna_feedback_opcional(erro: Exception) -> bool:
    texto = str(erro).lower()
    return any(
        trecho in texto
        for trecho in [
            "could not find",
            "schema cache",
            "column",
            "coluna",
            "does not exist",
            "pgrst204",
        ]
    )


def inserir_feedback(dados_feedback: dict) -> list[dict]:
    if not dados_feedback.get("empresa_id"):
        raise HTTPException(
            status_code=500,
            detail=(
                "empresa_id e obrigatorio para salvar feedbacks. Configure "
                "EMPRESA_ID_DEFAULT para o webhook do WhatsApp."
            ),
        )

    client = exigir_supabase()
    dados_limpos = {
        chave: valor
        for chave, valor in dados_feedback.items()
        if valor is not None
    }

    def inserir(dados: dict):
        return (
            client
            .table("feedbacks")
            .insert(dados)
            .execute()
        )

    try:
        resposta = inserir(dados_limpos)
    except Exception as erro:
        if not erro_indica_coluna_feedback_opcional(erro):
            raise

        dados_sem_campos_novos = {
            chave: valor
            for chave, valor in dados_limpos.items()
            if chave not in CAMPOS_FEEDBACK_NOVOS_IA
        }
        try:
            resposta = inserir(dados_sem_campos_novos)
        except Exception as segundo_erro:
            if not erro_indica_coluna_feedback_opcional(segundo_erro):
                raise

            dados_essenciais = {
                chave: valor
                for chave, valor in dados_limpos.items()
                if chave not in CAMPOS_FEEDBACK_OPCIONAIS_IA
            }
            resposta = inserir(dados_essenciais)

    return resposta.data or []
