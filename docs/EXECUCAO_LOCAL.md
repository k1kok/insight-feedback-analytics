# Execução local

## 1. Criar o ambiente Python

```powershell
python -m venv backend/venv
backend\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r backend/requirements.txt
```

## 2. Configurar variáveis

```powershell
Copy-Item .env.example backend/.env
```

Substitua os valores fictícios apenas no arquivo `backend/.env`. Para testar somente `/health`, as integrações externas podem permanecer sem configuração válida.

## 3. Preparar o Supabase

Em um projeto próprio e vazio, revise e execute manualmente:

1. `backend/supabase_feedbacks.sql`;
2. `supabase/correcoes.sql`;
3. `supabase/adicionar_campos_ia_feedbacks.sql`;
4. `supabase/whatsapp_ia_programacao.sql`;
5. `supabase/dados_teste.sql`, apenas se quiser dados fictícios.

Não execute esses arquivos automaticamente em produção.

## 4. Iniciar o backend

```powershell
Set-Location backend
python -m uvicorn main:app --host 127.0.0.1 --port 8010 --reload
```

Teste:

```powershell
Invoke-RestMethod http://127.0.0.1:8010/health
```

## 5. Iniciar o frontend

Em outro terminal, na raiz:

```powershell
python -m http.server 5500 --directory frontend
```

Abra `http://127.0.0.1:5500`.

## 6. Executar testes

```powershell
backend\venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
```

Node.js deve estar disponível para os testes que validam os arquivos JavaScript.

## Problemas comuns

- `401`: sessão inválida, expirada ou usuário sem vínculo em `funcionarios`.
- `500` no banco: variáveis do Supabase ausentes ou schema incompatível.
- falha no cadastro: confirmar CNPJ/token, tabela de códigos e transporte de e-mail.
- fallback da IA: chave ausente, integração desabilitada ou erro do Gemini.
- primeiro acesso lento: aguardar o timeout estendido mostrado pela interface.
- CORS: usar exatamente `http://127.0.0.1:5500` ou `http://localhost:5500`.
