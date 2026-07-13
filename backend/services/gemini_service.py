import json
import os
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from pydantic import BaseModel


BASE_DIR = Path(__file__).resolve().parents[1]
load_dotenv(dotenv_path=BASE_DIR / ".env")

GEMINI_MODEL_PADRAO = "gemini-3.5-flash"
GEMINI_API_VERSION = "v1beta"
SENTIMENTOS_VALIDOS = {"positivo", "negativo", "neutro"}
CATEGORIAS_TEXTO_VALIDAS = {"atendimento", "prazo", "qualidade", "preco", "sistema", "outro"}
CATEGORIAS_AUDIO_VALIDAS = {"atendimento", "produto", "preco", "tempo_espera", "suporte", "outros"}
CATEGORIAS_AUDIO_PARA_PROJETO = {
    "atendimento": "atendimento",
    "produto": "qualidade",
    "preco": "preco",
    "tempo_espera": "prazo",
    "suporte": "atendimento",
    "outros": "outro",
}
EMOCOES_VALIDAS = {"satisfeito", "neutro", "frustrado", "irritado", "triste", "outro"}


class GeminiAudioError(RuntimeError):
    pass


class AnaliseFeedbackTexto(BaseModel):
    sentimento: Literal["positivo", "negativo", "neutro"]
    categoria: Literal["atendimento", "prazo", "qualidade", "preco", "sistema", "outro"]
    urgencia: Literal["baixa", "media", "alta"]
    resumo_ia: str
    resposta_sugerida: str
    cliente_precisa_retorno: bool


class AnaliseFeedbackAudio(BaseModel):
    transcricao: str
    resumo: str
    sentimento: Literal["positivo", "neutro", "negativo"]
    categoria: Literal["atendimento", "produto", "preco", "tempo_espera", "suporte", "outros"]
    tags: list[str]
    emocao: Literal["satisfeito", "neutro", "frustrado", "irritado", "triste", "outro"]
    confianca: float
    resposta_sugerida: str


def obter_gemini_model() -> str:
    return os.getenv("GEMINI_MODEL", GEMINI_MODEL_PADRAO).strip() or GEMINI_MODEL_PADRAO


def _criar_cliente_gemini(api_key: str):
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(api_version=GEMINI_API_VERSION),
    )


def _erro_gemini_seguro(exc: Exception, api_key: str = "") -> str:
    if isinstance(exc, errors.APIError):
        codigo = f"HTTP {exc.code}: " if exc.code else ""
        mensagem = str(exc.message or "Falha na API Gemini.")
    else:
        codigo = ""
        mensagem = str(exc or "Falha desconhecida na integracao Gemini.")

    if api_key:
        mensagem = mensagem.replace(api_key, "[REDACTED]")
    mensagem = re.sub(r"([?&]key=)[^&\s]+", r"\1[REDACTED]", mensagem, flags=re.IGNORECASE)
    mensagem = re.sub(
        r"(x-goog-api-key\s*[:=]\s*)[^,;\s]+",
        r"\1[REDACTED]",
        mensagem,
        flags=re.IGNORECASE,
    )
    return f"{codigo}{mensagem}"[:600]


def _log_gemini(etapa: str, modelo: str, detalhe: str | None = None) -> None:
    mensagem = f"[InSight] Gemini {etapa}. modelo={modelo}; api={GEMINI_API_VERSION}"
    if detalhe:
        mensagem += f"; erro={detalhe}"
    print(mensagem, flush=True)


def _limpar_json_ia(texto: str) -> dict:
    conteudo = str(texto or "").strip()
    conteudo = re.sub(r"^```(?:json)?", "", conteudo, flags=re.IGNORECASE).strip()
    conteudo = re.sub(r"```$", "", conteudo).strip()
    inicio = conteudo.find("{")
    fim = conteudo.rfind("}")
    if inicio >= 0 and fim >= inicio:
        conteudo = conteudo[inicio:fim + 1]
    return json.loads(conteudo)


def _dados_resposta_gemini(resposta) -> dict:
    dados = getattr(resposta, "parsed", None)
    if isinstance(dados, BaseModel):
        return dados.model_dump()
    if isinstance(dados, dict):
        return dados
    return _limpar_json_ia(_texto_resposta_gemini(resposta))


def _limitar_opcao(valor: str, opcoes: set[str], padrao: str) -> str:
    valor_normalizado = str(valor or "").strip().lower()
    return valor_normalizado if valor_normalizado in opcoes else padrao


def _normalizar_categoria_audio(valor: str) -> str:
    categoria_audio = _limitar_opcao(valor, CATEGORIAS_AUDIO_VALIDAS, "outros")
    return CATEGORIAS_AUDIO_PARA_PROJETO.get(categoria_audio, "outro")


def _normalizar_confianca(valor) -> float:
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, min(1.0, numero))


def _normalizar_tags(valor) -> list[str]:
    if not isinstance(valor, list):
        return []
    tags = []
    for item in valor:
        tag = re.sub(r"\s+", " ", str(item or "").strip().lower())
        if tag and tag not in tags:
            tags.append(tag[:40])
    return tags[:8]


def _trecho_feedback(mensagem: str, limite: int = 110) -> str:
    trecho = re.sub(r"\s+", " ", str(mensagem or "").strip())
    if len(trecho) > limite:
        trecho = trecho[:limite].rstrip(" ,.;:-") + "..."
    return trecho or "a situacao informada"


def _resposta_sugerida_fallback(mensagem: str, sentimento: str) -> str:
    trecho = _trecho_feedback(mensagem)
    if sentimento == "negativo":
        return (
            f'Olá! Sentimos muito pela situação relatada: "{trecho}". '
            "Vamos verificar o ocorrido com atenção."
        )
    if sentimento == "neutro":
        return (
            f'Olá! Obrigado por compartilhar sua mensagem: "{trecho}". '
            "Vamos analisar as informações com atenção."
        )
    return ""


def _normalizar_resposta_sugerida(
    valor: str | None,
    mensagem: str,
    sentimento: str,
) -> str:
    if sentimento not in {"negativo", "neutro"}:
        return ""
    resposta = re.sub(r"\s+", " ", str(valor or "").strip())
    return resposta[:400] if resposta else _resposta_sugerida_fallback(mensagem, sentimento)


def _analisar_sentimento_fallback(texto: str) -> str:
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


def _fallback(mensagem: str, erro: str | None = None) -> dict:
    texto = str(mensagem or "").lower()
    sentimento = _analisar_sentimento_fallback(texto)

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

    resposta = _resposta_sugerida_fallback(mensagem, sentimento)

    cliente_precisa_retorno = urgencia == "alta" or any(
        p in texto
        for p in ["retorno", "me liga", "me ligue", "contato", "resolver", "reembolso", "cancelar"]
    )

    return {
        "sentimento": sentimento,
        "categoria": categoria,
        "urgencia": urgencia,
        "resumo_ia": resumo,
        "resumo": resumo,
        "resposta_sugerida": resposta,
        "cliente_precisa_retorno": cliente_precisa_retorno,
        "ia_modelo": "fallback",
        "ia_processado_em": datetime.now(timezone.utc).isoformat(),
        "ia_erro": erro,
    }


def analisar_feedback_ia(mensagem: str) -> dict:
    texto = str(mensagem or "").strip()
    if not texto:
        return _fallback(texto, "Mensagem vazia.")

    gemini_enabled = os.getenv("GEMINI_ENABLED", "true").strip().lower() == "true"
    gemini_api_key = os.getenv("GEMINI_API_KEY", "")
    gemini_model = obter_gemini_model()

    if not gemini_enabled or not gemini_api_key:
        return _fallback(
            texto,
            None if not gemini_enabled else "GEMINI_API_KEY ausente.",
        )

    prompt = f"""
Classifique o feedback abaixo e responda somente com JSON valido.
Use portugues brasileiro. Nao inclua markdown.
O campo categoria deve ser somente uma destas opcoes:
atendimento, prazo, qualidade, preco, sistema, outro.
Se a mensagem falar de demora, atraso ou espera, use "prazo" quando o contexto
for prazo, entrega, fila ou tempo de conclusao; use "atendimento" quando o
contexto for resposta, suporte ou contato humano.
Quando o sentimento for negativo ou neutro, preencha resposta_sugerida com uma
mensagem curta, educada e profissional em portugues brasileiro. A mensagem deve
se referir ao problema ou assunto real do feedback, sem inventar fatos, prazos ou
promessas. Quando o sentimento for positivo, use uma string vazia nesse campo.

Feedback: {texto}
""".strip()
    _log_gemini("iniciando analise de texto", gemini_model)
    try:
        with _criar_cliente_gemini(gemini_api_key) as client:
            resposta = client.models.generate_content(
                model=gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.2,
                    response_mime_type="application/json",
                    response_schema=AnaliseFeedbackTexto,
                ),
            )
        dados = _dados_resposta_gemini(resposta)
        resumo = str(dados.get("resumo_ia") or dados.get("resumo") or texto[:140]).strip()[:300]
        sentimento = _limitar_opcao(
            dados.get("sentimento"),
            {"positivo", "negativo", "neutro"},
            "neutro",
        )
        resposta_sugerida = _normalizar_resposta_sugerida(
            dados.get("resposta_sugerida"),
            texto,
            sentimento,
        )
        _log_gemini("analise de texto concluida", gemini_model)
        return {
            "sentimento": sentimento,
            "categoria": _limitar_opcao(
                dados.get("categoria"),
                CATEGORIAS_TEXTO_VALIDAS,
                "outro",
            ),
            "urgencia": _limitar_opcao(
                dados.get("urgencia"),
                {"baixa", "media", "alta"},
                "media",
            ),
            "resumo_ia": resumo,
            "resumo": resumo,
            "resposta_sugerida": resposta_sugerida,
            "cliente_precisa_retorno": bool(dados.get("cliente_precisa_retorno")),
            "ia_modelo": gemini_model,
            "ia_processado_em": datetime.now(timezone.utc).isoformat(),
            "ia_erro": None,
        }
    except Exception as exc:
        erro = _erro_gemini_seguro(exc, gemini_api_key)
        _log_gemini("falhou; usando fallback", gemini_model, erro)
        return _fallback(texto, erro)


def _sufixo_audio(mime_type: str) -> str:
    mime = str(mime_type or "").lower()
    if "ogg" in mime or "opus" in mime:
        return ".ogg"
    if "mpeg" in mime or "mp3" in mime:
        return ".mp3"
    if "mp4" in mime or "m4a" in mime:
        return ".m4a"
    if "wav" in mime:
        return ".wav"
    if "webm" in mime:
        return ".webm"
    if "amr" in mime:
        return ".amr"
    return ".audio"


def _texto_resposta_gemini(resposta) -> str:
    texto = getattr(resposta, "text", None)
    if texto:
        return str(texto)
    try:
        return resposta.candidates[0].content.parts[0].text
    except Exception:
        return ""


def _executavel_ffmpeg() -> str:
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        ffmpeg = shutil.which("ffmpeg")
        if ffmpeg:
            return ffmpeg
    raise GeminiAudioError("FFmpeg nao encontrado para converter o audio.")


def _converter_para_wav(origem: str) -> str:
    destino = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")
    destino.close()
    comando = [
        _executavel_ffmpeg(),
        "-y",
        "-i",
        origem,
        "-ac",
        "1",
        "-ar",
        "16000",
        destino.name,
    ]
    processo = subprocess.run(
        comando,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=60,
    )
    if processo.returncode != 0:
        try:
            os.unlink(destino.name)
        except OSError:
            pass
        raise GeminiAudioError("Falha ao converter audio para WAV.")
    return destino.name


def _gerar_conteudo_com_arquivo(client, modelo: str, caminho: str, mime_type: str, prompt: str):
    from google.genai import types

    arquivo = None
    try:
        try:
            arquivo = client.files.upload(
                file=caminho,
                config=types.UploadFileConfig(mime_type=mime_type),
            )
        except TypeError:
            arquivo = client.files.upload(file=caminho)

        return client.models.generate_content(
            model=modelo,
            contents=[prompt, arquivo],
            config=types.GenerateContentConfig(
                temperature=0.2,
                response_mime_type="application/json",
                response_schema=AnaliseFeedbackAudio,
            ),
        )
    finally:
        if arquivo is not None:
            try:
                client.files.delete(name=arquivo.name)
            except Exception:
                pass


def _analisar_audio_por_arquivo(caminho: str, mime_type: str, prompt: str, modelo: str, api_key: str) -> dict:
    with _criar_cliente_gemini(api_key) as client:
        resposta = _gerar_conteudo_com_arquivo(client, modelo, caminho, mime_type, prompt)
    dados = _dados_resposta_gemini(resposta)
    if not dados:
        raise GeminiAudioError("Gemini nao retornou conteudo para o audio.")
    return dados


def _validar_resultado_audio(dados: dict, modelo: str) -> dict:
    transcricao = str(dados.get("transcricao") or "").strip()
    resumo = str(dados.get("resumo") or dados.get("resumo_ia") or "").strip()
    if not transcricao:
        transcricao = "Audio recebido sem fala reconhecivel."
    if not resumo:
        resumo = transcricao[:180]

    sentimento = _limitar_opcao(dados.get("sentimento"), SENTIMENTOS_VALIDOS, "neutro")
    categoria = _normalizar_categoria_audio(dados.get("categoria"))
    emocao = _limitar_opcao(dados.get("emocao"), EMOCOES_VALIDAS, "outro")
    tags = _normalizar_tags(dados.get("tags"))
    confianca = _normalizar_confianca(dados.get("confianca"))

    resposta_sugerida = _normalizar_resposta_sugerida(
        dados.get("resposta_sugerida"),
        transcricao,
        sentimento,
    )

    return {
        "transcricao": transcricao[:4000],
        "resumo": resumo[:300],
        "resumo_ia": resumo[:300],
        "sentimento": sentimento,
        "categoria": categoria,
        "tags": tags,
        "emocao": emocao,
        "confianca": confianca,
        "urgencia": "alta" if sentimento == "negativo" and emocao in {"irritado", "frustrado"} else "media",
        "resposta_sugerida": resposta_sugerida,
        "cliente_precisa_retorno": sentimento == "negativo",
        "ia_modelo": modelo,
        "ia_processado_em": datetime.now(timezone.utc).isoformat(),
        "ia_erro": None,
    }


def analisar_audio_feedback_ia(audio_bytes: bytes, mime_type: str, nome_arquivo: str | None = None) -> dict:
    if os.getenv("ENABLE_AUDIO_ANALYSIS", "true").strip().lower() != "true":
        raise GeminiAudioError("Analise de audio desativada por ENABLE_AUDIO_ANALYSIS.")

    modelo = obter_gemini_model()
    _log_gemini("iniciando analise de audio", modelo)
    gemini_api_key = os.getenv("GEMINI_API_KEY", "")
    if not gemini_api_key:
        raise GeminiAudioError("GEMINI_API_KEY ausente.")

    if not audio_bytes:
        raise GeminiAudioError("Audio vazio.")

    mime = str(mime_type or "application/octet-stream").split(";")[0].strip().lower()
    if not mime.startswith("audio/") and mime not in {"application/ogg", "video/ogg"}:
        raise GeminiAudioError(f"MIME type nao suportado para audio: {mime or 'ausente'}.")

    prompt = """
Transcreva e classifique este feedback em audio. Responda somente com JSON valido,
sem Markdown e sem bloco de codigo. Nao invente conteudo quando o audio estiver
incompreensivel. Quando nao houver fala reconhecivel, deixe isso claro em
transcricao e resumo.

Classifique sentimento, categoria e emocao somente entre as opcoes definidas
pelo esquema de resposta. A confianca deve estar entre 0.0 e 1.0.
Quando o sentimento for negativo ou neutro, preencha resposta_sugerida com uma
mensagem curta, educada e profissional, baseada no que foi realmente dito no
audio e sem inventar fatos ou promessas. Para sentimento positivo, use string
vazia nesse campo.
""".strip()

    caminhos_temporarios = []
    origem = tempfile.NamedTemporaryFile(
        delete=False,
        suffix=_sufixo_audio(mime),
        prefix="insight-whatsapp-audio-",
    )
    try:
        origem.write(audio_bytes)
        origem.close()
        caminhos_temporarios.append(origem.name)

        try:
            dados = _analisar_audio_por_arquivo(origem.name, mime, prompt, modelo, gemini_api_key)
        except Exception as erro_original:
            if "ogg" not in mime and "opus" not in mime:
                raise
            wav = _converter_para_wav(origem.name)
            caminhos_temporarios.append(wav)
            try:
                dados = _analisar_audio_por_arquivo(wav, "audio/wav", prompt, modelo, gemini_api_key)
            except Exception as erro_convertido:
                raise GeminiAudioError(
                    "Gemini rejeitou o audio original e a conversao falhou: "
                    f"{_erro_gemini_seguro(erro_convertido, gemini_api_key)}"
                ) from erro_original

        resultado = _validar_resultado_audio(dados, modelo)
        _log_gemini("analise de audio concluida", modelo)
        return resultado
    except Exception as exc:
        erro = _erro_gemini_seguro(exc, gemini_api_key)
        _log_gemini("analise de audio falhou", modelo, erro)
        raise GeminiAudioError(erro) from exc
    finally:
        try:
            origem.close()
        except Exception:
            pass
        for caminho in caminhos_temporarios:
            try:
                os.unlink(caminho)
            except OSError:
                pass
