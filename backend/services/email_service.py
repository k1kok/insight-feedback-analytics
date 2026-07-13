import os
import re
import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path
from dotenv import load_dotenv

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


def _smtp_port() -> int:
    valor = os.getenv("SMTP_PORT", "587").strip()
    try:
        return int(valor)
    except ValueError as exc:
        raise SMTPConfigError("SMTP_PORT precisa ser um numero inteiro.") from exc


def _smtp_config() -> dict:
    config = {
        "host": os.getenv("SMTP_HOST", "").strip(),
        "port": _smtp_port(),
        "user": os.getenv("SMTP_USER", "").strip(),
        "password": os.getenv("SMTP_PASSWORD", ""),
        "from_email": os.getenv("SMTP_FROM", "").strip(),
        "from_name": os.getenv("SMTP_FROM_NAME", "InSight").strip() or "InSight",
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


def _validar_email(email: str) -> str:
    destinatario = str(email or "").strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", destinatario):
        raise EmailInvalidoError("E-mail invalido.")
    return destinatario


def enviar_email(destinatario: str, assunto: str, corpo: str) -> None:
    config = _smtp_config()
    destinatario = _validar_email(destinatario)

    mensagem = EmailMessage()
    mensagem["Subject"] = assunto
    mensagem["From"] = f"{config['from_name']} <{config['from_email']}>"
    mensagem["To"] = destinatario
    mensagem.set_content(corpo)

    try:
        with smtplib.SMTP(config["host"], config["port"], timeout=20) as servidor:
            servidor.starttls(context=ssl.create_default_context())
            servidor.login(config["user"], config["password"])
            servidor.send_message(mensagem)
    except smtplib.SMTPAuthenticationError as exc:
        raise SMTPAuthError("Falha de autenticacao SMTP.") from exc
    except smtplib.SMTPException as exc:
        raise SMTPEnvioError("Falha ao enviar e-mail via SMTP.") from exc
    except OSError as exc:
        raise SMTPEnvioError("Nao foi possivel conectar ao servidor SMTP.") from exc


def enviar_codigo_confirmacao(destinatario: str, codigo: str) -> None:
    assunto = "Codigo de confirmacao - InSight"
    minutos_expiracao = os.getenv("CADASTRO_CODIGO_MINUTOS", "15").strip() or "15"
    corpo = f"""Ola!

Seu codigo de confirmacao do InSight e:

{codigo}

Esse codigo expira em {minutos_expiracao} minutos. Se voce nao solicitou esse codigo, ignore este e-mail.

Equipe InSight
"""
    enviar_email(destinatario, assunto, corpo)
    
