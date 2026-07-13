"""Verificacao somente leitura da conexao e das colunas esperadas no Supabase."""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from supabase import create_client


PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / "backend" / ".env")

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY")

TABELAS = {
    "empresas": "id,nome,cnpj,token_cadastro,status,criado_em",
    "funcionarios": "id,empresa_id,nome,email,cargo,criado_em",
    "feedbacks": "id,empresa_id,cliente,telefone,mensagem,tipo,sentimento,origem,data",
    "cadastro_email_codigos": "id,email,codigo_hash,criado_em,expira_em,usado",
}


def main():
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        print(
            "PENDENTE: defina SUPABASE_URL e SUPABASE_SERVICE_ROLE_KEY no ambiente "
            "para executar a verificacao real. Nenhum dado sera alterado."
        )
        return 2

    cliente = create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)
    falhas = []

    for tabela, colunas in TABELAS.items():
        try:
            cliente.table(tabela).select(colunas).limit(0).execute()
            print(f"OK: public.{tabela}")
        except Exception as erro:
            falhas.append(tabela)
            print(f"ERRO: public.{tabela}: {str(erro)[:300]}")

    try:
        cliente.auth.admin.list_users(page=1, per_page=1)
        print("OK: Supabase Auth Admin acessivel pela Service Role")
    except Exception as erro:
        falhas.append("auth.admin")
        print(f"ERRO: Supabase Auth Admin: {str(erro)[:300]}")

    if falhas:
        print("Falhas:", ", ".join(falhas))
        return 1

    print("Verificacao real concluida sem gravar dados.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

