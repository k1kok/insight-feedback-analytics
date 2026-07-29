# Contribuindo

## Ambiente

1. Crie um fork ou branch de trabalho.
2. Configure um ambiente virtual local.
3. Copie `.env.example` para `backend/.env`.
4. Use somente credenciais próprias e dados fictícios.

## Padrões

- Não incluir segredos, logs, ZIPs, ambientes virtuais ou dados pessoais.
- Preservar a porta local `8010`.
- Manter a URL do backend centralizada em `frontend/js/config.js`.
- Não fazer chamadas reais de Meta, Gemini, Brevo ou Supabase em testes automatizados.
- Atualizar testes e documentação junto com mudanças de comportamento.
- Manter mensagens de erro compreensíveis para o frontend.

## Validação

```powershell
backend\venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
git diff --check
git status --short
```

## Commits sugeridos

Use mensagens objetivas:

```text
chore: proteger arquivos locais e exemplos de ambiente
fix: mascarar dados sensiveis nos logs do backend
feat: adicionar feedback visual para inicializacao lenta
docs: preparar documentacao de portfolio
test: ampliar verificacoes de seguranca e execucao local
```
