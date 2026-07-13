import os
import re
import smtplib
import ssl
import time
from html import escape
from email.message import EmailMessage
from pathlib import Path
from dotenv import load_dotenv
import httpx

BASE_DIR = Path(__file__).resolve().parents[1]
load_dotenv(dotenv_path=BASE_DIR / ".env")


class EmailServiceError(Exception):
    """Erro base para falhas de envio de e-mail."""


class SMTPConfigError(EmailServiceError):
    pass


class SMTPAuthError(EmailServiceError):
    pass


class EmailInvalidoError(EmailServiceError):
    pass


class SMTPEnvioError(EmailServiceError):
    pass


BREVO_API_URL = "https://api.brevo.com/v3/smtp/email"


def _smtp_port() -> int:
    valor = os.getenv("SMTP_PORT", "587").strip()
    try:
        return int(valor)
    except ValueError as exc:
        raise SMTPConfigError("SMTP_PORT precisa ser um numero inteiro.") from exc


def _smtp_timeout() -> float:
    valor = os.getenv("SMTP_TIMEOUT_SEGUNDOS", "10").strip()
    try:
        timeout = float(valor)
    except ValueError as exc:
        raise SMTPConfigError("SMTP_TIMEOUT_SEGUNDOS precisa ser numerico.") from exc
    if not 3 <= timeout <= 30:
        raise SMTPConfigError("SMTP_TIMEOUT_SEGUNDOS deve ficar entre 3 e 30.")
    return timeout


def _smtp_config() -> dict:
    config = {
        "host": os.getenv("SMTP_HOST", "").strip(),
        "port": _smtp_port(),
        "user": os.getenv("SMTP_USER", "").strip(),
        "password": os.getenv("SMTP_PASSWORD", ""),
        "from_email": os.getenv("SMTP_FROM", "").strip(),
        "from_name": os.getenv("SMTP_FROM_NAME", "InSight").strip() or "InSight",
        "timeout": _smtp_timeout(),
    }

    faltando = [
        nome
        for nome, valor in [
            ("SMTP_HOST", config["host"]),
            ("SMTP_USER", config["user"]),
            ("SMTP_PASSWORD", config["password"]),
            ("SMTP_FROM", config["from_email"]),
        ]
        if not valor
    ]
    if faltando:
        raise SMTPConfigError(
            "Configuracao SMTP incompleta. Variaveis ausentes: "
            + ", ".join(faltando)
            + "."
        )

    return config


def _email_transport() -> str:
    transporte = os.getenv("EMAIL_TRANSPORT", "auto").strip().lower()
    if transporte == "auto":
        return "brevo_api" if os.getenv("BREVO_API_KEY", "").strip() else "smtp"
    if transporte not in {"smtp", "brevo_api"}:
        raise SMTPConfigError("EMAIL_TRANSPORT deve ser auto, smtp ou brevo_api.")
    return transporte


def _brevo_config() -> dict:
    api_key = os.getenv("BREVO_API_KEY", "").strip()
    from_email = os.getenv("SMTP_FROM", "").strip()
    from_name = os.getenv("SMTP_FROM_NAME", "InSight").strip() or "InSight"
    if not api_key or not from_email:
        raise SMTPConfigError(
            "BREVO_API_KEY e SMTP_FROM sao obrigatorios para o transporte brevo_api."
        )
    return {
        "api_key": api_key,
        "from_email": from_email,
        "from_name": from_name,
        "timeout": _smtp_timeout(),
    }


def _validar_email(email: str) -> str:
    destinatario = str(email or "").strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", destinatario):
        raise EmailInvalidoError("E-mail invalido.")
    return destinatario


def _mascarar_email(email: str) -> str:
    usuario, dominio = email.lower().split("@", 1)
    return f"{usuario[:1] or '*'}***@{dominio}"


def _log_email(mensagem: str) -> None:
    print(f"[InSight] email_confirmacao {mensagem}", flush=True)


def enviar_email(
    destinatario: str,
    assunto: str,
    corpo: str,
    corpo_html: str | None = None,
) -> None:
    config = _smtp_config()
    destinatario = _validar_email(destinatario)
    inicio_total = time.perf_counter()
    _log_email(f"inicio destinatario={_mascarar_email(destinatario)}")

    mensagem = EmailMessage()
    mensagem["Subject"] = assunto
    mensagem["From"] = f"{config['from_name']} <{config['from_email']}>"
    mensagem["To"] = destinatario
    mensagem.set_content(corpo)
    if corpo_html:
        mensagem.add_alternative(corpo_html, subtype="html")

    try:
        inicio = time.perf_counter()
        with smtplib.SMTP(
            config["host"],
            config["port"],
            timeout=config["timeout"],
        ) as servidor:
            _log_email(
                f"smtp_conectado duracao_ms={round((time.perf_counter() - inicio) * 1000)}"
            )
            servidor.starttls(context=ssl.create_default_context())
            servidor.login(config["user"], config["password"])
            recusados = servidor.send_message(mensagem)
            if recusados:
                raise smtplib.SMTPRecipientsRefused(recusados)
        _log_email(
            "aceito_pelo_servidor "
            f"duracao_ms={round((time.perf_counter() - inicio_total) * 1000)}"
        )
    except smtplib.SMTPAuthenticationError as exc:
        _log_email("falhou tipo=SMTPAuthenticationError")
        raise SMTPAuthError("Falha de autenticacao SMTP.") from exc
    except smtplib.SMTPRecipientsRefused as exc:
        _log_email("falhou tipo=SMTPRecipientsRefused")
        raise SMTPEnvioError("O servidor SMTP recusou o destinatario.") from exc
    except smtplib.SMTPException as exc:
        _log_email(f"falhou tipo={type(exc).__name__}")
        raise SMTPEnvioError("Falha ao enviar e-mail via SMTP.") from exc
    except TimeoutError as exc:
        _log_email("falhou tipo=TimeoutError")
        raise SMTPEnvioError("Tempo limite excedido ao acessar o SMTP.") from exc
    except OSError as exc:
        _log_email(f"falhou tipo={type(exc).__name__}")
        raise SMTPEnvioError("Nao foi possivel conectar ao servidor SMTP.") from exc


def enviar_email_brevo_api(
    destinatario: str,
    assunto: str,
    corpo: str,
    corpo_html: str,
    *,
    idempotency_key: str | None = None,
) -> None:
    config = _brevo_config()
    destinatario = _validar_email(destinatario)
    inicio = time.perf_counter()
    _log_email(f"brevo_api_inicio destinatario={_mascarar_email(destinatario)}")
    payload = {
        "sender": {
            "name": config["from_name"],
            "email": config["from_email"],
        },
        "to": [{"email": destinatario}],
        "subject": assunto,
        "htmlContent": corpo_html,
        "textContent": corpo,
        "tags": ["cadastro-insight"],
    }
    if idempotency_key:
        payload["headers"] = {"Idempotency-Key": idempotency_key}

    try:
        resposta = httpx.post(
            BREVO_API_URL,
            headers={
                "accept": "application/json",
                "api-key": config["api_key"],
                "content-type": "application/json",
            },
            json=payload,
            timeout=config["timeout"],
        )
    except httpx.TimeoutException as exc:
        _log_email("falhou tipo=TimeoutError transporte=brevo_api")
        raise SMTPEnvioError("Tempo limite excedido ao acessar a API do Brevo.") from exc
    except httpx.HTTPError as exc:
        _log_email(f"falhou tipo={type(exc).__name__} transporte=brevo_api")
        raise SMTPEnvioError("Nao foi possivel acessar a API do Brevo.") from exc

    if resposta.status_code in {401, 403}:
        _log_email("falhou tipo=BrevoAPIAuthenticationError")
        raise SMTPAuthError("Falha de autenticacao na API do Brevo.")
    if resposta.status_code != 201:
        _log_email(
            f"falhou tipo=BrevoAPIError status={resposta.status_code}"
        )
        raise SMTPEnvioError("A API do Brevo recusou o envio do e-mail.")
    try:
        message_id = resposta.json().get("messageId")
    except (TypeError, ValueError):
        message_id = None
    if not message_id:
        _log_email("falhou tipo=BrevoAPIRespostaInvalida")
        raise SMTPEnvioError("A API do Brevo nao confirmou o envio do e-mail.")
    _log_email(
        "brevo_api_aceito "
        f"duracao_ms={round((time.perf_counter() - inicio) * 1000)}"
    )


def enviar_codigo_confirmacao(
    destinatario: str,
    codigo: str,
    *,
    idempotency_key: str | None = None,
) -> str:
    assunto = "Seu codigo de confirmacao do InSight"
    minutos_expiracao = os.getenv("CADASTRO_CODIGO_MINUTOS", "15").strip() or "15"
    corpo = f"""Ola!

Seu codigo de confirmacao do InSight e:

{codigo}

Esse codigo expira em {minutos_expiracao} minutos. Se voce nao solicitou esse codigo, ignore este e-mail.

Equipe InSight
"""
    corpo_html = f"""<!doctype html>
<html lang="pt-BR">
  <body style="font-family:Arial,sans-serif;color:#1f2937;line-height:1.5">
    <h1 style="font-size:22px">InSight</h1>
    <p>Use o codigo abaixo para confirmar seu cadastro:</p>
    <p style="font-size:30px;font-weight:700;letter-spacing:6px">{escape(codigo)}</p>
    <p>O codigo expira em {escape(minutos_expiracao)} minutos.</p>
    <p>Se voce nao solicitou este cadastro, ignore este e-mail.</p>
    <p>Equipe InSight</p>
  </body>
</html>"""
    if _email_transport() == "brevo_api":
        enviar_email_brevo_api(
            destinatario,
            assunto,
            corpo,
            corpo_html,
            idempotency_key=idempotency_key,
        )
        return "brevo_api"
    enviar_email(destinatario, assunto, corpo, corpo_html)
    return "smtp"
    
