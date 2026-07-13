# Integração do InSight com WhatsApp Cloud API

## Situação da integração

> A integração com a WhatsApp Cloud API foi implementada no backend, incluindo webhook, processamento de mensagens e preparação de respostas. Entretanto, o envio real de mensagens permanece indisponível devido ao bloqueio da conta comercial pela Meta, cuja liberação depende do processo de verificação comercial e cadastro empresarial.

O erro observado na conta utilizada pelo projeto é o código Meta `131031`, com o título `Business Account locked`. Essa condição é externa ao InSight. O backend reconhece o bloqueio, preserva o feedback já processado e não declara que a resposta foi enviada.

## Arquitetura do fluxo

1. A Meta verifica o endpoint por `GET /webhook/whatsapp` usando `WHATSAPP_VERIFY_TOKEN`.
2. Eventos chegam por `POST /webhook/whatsapp`.
3. Quando habilitada, a assinatura `X-Hub-Signature-256` é validada sobre o corpo bruto.
4. O payload é interpretado e as mensagens são extraídas.
5. `processar_mensagem_whatsapp` identifica empresa, telefone, cliente e etapa da conversa.
6. Texto é analisado pelo Gemini. Áudio é consultado e baixado da Meta, transcrito e analisado pelo Gemini.
7. Se o Gemini textual falhar, o serviço devolve uma classificação heurística simples com `ia_modelo=fallback` e registra a causa em `ia_erro`.
8. O feedback é salvo no Supabase antes da tentativa de resposta externa.
9. A resposta é preparada internamente.
10. O controle de envio decide entre desabilitado, simulado ou Meta.
11. Uma falha da Meta produz um resultado controlado e não desfaz o feedback salvo.

## Processamento de texto e áudio

Mensagens de texto usam `analisar_feedback_ia`, que normaliza sentimento, categoria, urgência, resumo e necessidade de retorno. Erros de rede, HTTP 429, 500, 503, timeout ou formato inválido do Gemini são capturados pelo serviço textual e acionam o fallback.

Mensagens de áudio usam o identificador de mídia recebido no webhook. O backend consulta a Graph API, limita o tamanho, baixa os bytes e chama `analisar_audio_feedback_ia`. Se não houver áudio ou transcrição utilizável, o fluxo não inventa conteúdo. Essa dependência exige acesso válido à mídia na Meta mesmo quando o envio de respostas está desabilitado.

## Salvamento no Supabase

O feedback inclui `empresa_id` e é inserido em `feedbacks`. Campos novos de IA têm compatibilidade gradual caso o schema ainda não os possua. O envio da resposta ocorre somente depois desse salvamento. Erro da Meta não remove nem altera o feedback já persistido.

## Preparação e controle da resposta

Variáveis relevantes:

- `WHATSAPP_AUTO_REPLY=true`: permite preparar e encaminhar respostas automáticas.
- `WHATSAPP_SEND_RESPONSES=false`: ativa o modo somente recebimento e impede que o fluxo encaminhe respostas para a Meta.
- `WHATSAPP_SEND_ENABLED=false`: controle mestre do envio externo.
- `WHATSAPP_SEND_MODE=mock`: simulação de desenvolvimento quando o controle mestre está habilitado.
- `WHATSAPP_SEND_MODE=meta`: usa a WhatsApp Cloud API quando o controle mestre está habilitado.

Com `WHATSAPP_SEND_RESPONSES=false`, o webhook continua processando texto/áudio, Gemini/fallback e Supabase, mas interrompe o fluxo antes de chamar `enviar_mensagem_whatsapp`. A própria função de envio também possui uma segunda barreira e não chama `resposta_json_http`. Consultas GET necessárias para baixar áudio recebido da Meta permanecem ativas.

Com `WHATSAPP_SEND_ENABLED=false`, a barreira legada de envio externo também permanece ativa. Para uma apresentação somente recebimento, mantenha as duas variáveis em `false`.

Com `WHATSAPP_SEND_ENABLED=true` e `WHATSAPP_SEND_MODE=mock`, nenhuma chamada externa é feita e o resultado usa `status=simulado`, deixando explícito que não houve envio real.

Com `WHATSAPP_SEND_ENABLED=true` e `WHATSAPP_SEND_MODE=meta`, o backend pode tentar o envio real. Isso não significa que a conta atual esteja liberada ou que o envio tenha sido validado em produção.

## Resultado interno do envio

Os estados possíveis são:

- `enviado`: a Meta retornou um identificador de mensagem.
- `desabilitado`: o controle mestre ou a resposta automática bloqueou o envio.
- `simulado`: execução local sem mensagem externa.
- `bloqueado_meta`: código `131031` ou título `Business Account locked`.
- `falha_temporaria`: timeout, limite 429, HTTP 500/503 ou indisponibilidade de rede.
- `erro_configuracao`: credenciais ausentes, HTTP 401 ou 403.
- `erro_desconhecido`: HTTP 400 não classificado ou resposta inesperada da Meta.

O contrato inclui `enviado`, `status`, `codigo`, `categoria`, `motivo` e `temporario`. Corpos brutos de erro e credenciais não são registrados.

## Bloqueio comercial 131031

Quando a Meta retorna `131031`, o backend registra:

```text
[InSight] Feedback processado e salvo com sucesso.
[InSight] Resposta WhatsApp nao enviada.
[InSight] Motivo: Conta comercial bloqueada pela Meta.
[InSight] Codigo Meta: 131031.
```

A liberação depende da verificação empresarial da Meta, incluindo os dados cadastrais e o CNPJ. Não há correção de código capaz de remover esse bloqueio externo.

## Rotas de diagnóstico e demonstração

`ENABLE_DEBUG_ROUTES=false` bloqueia com HTTP 404:

- `GET /debug/env-whatsapp`
- `POST /teste-email`
- `POST /ia/testar`
- `POST /teste/audio`
- `POST /whatsapp/simular-conversa`

Quando habilitado localmente, `/debug/env-whatsapp` mostra somente estados booleanos ou `configurado/ausente`. Nunca retorna tokens. A simulação usa o processamento central, identifica a execução como “Modo de demonstração” e devolve “Resposta externa não enviada”, sem fabricar identificador da Meta.

## Validação opcional da assinatura

Configuração local padrão:

```env
WHATSAPP_VERIFY_SIGNATURE=false
META_APP_SECRET=
```

Em produção, configure `META_APP_SECRET` no ambiente e use `WHATSAPP_VERIFY_SIGNATURE=true`. O POST será validado com HMAC-SHA256 e comparação de tempo constante. Assinatura ausente ou inválida retorna HTTP 403. Se a validação for habilitada sem segredo, o endpoint retorna HTTP 503 de configuração, mas o backend continua iniciando. A verificação GET não é alterada.

## Ativação futura do envio real

Depois da liberação e verificação comercial pela Meta:

1. Confirmar o aplicativo, número e permissões na Meta Business.
2. Configurar `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_VERIFY_TOKEN` e `META_APP_SECRET` somente no backend.
3. Habilitar `WHATSAPP_VERIFY_SIGNATURE=true`.
4. Definir `WHATSAPP_SEND_MODE=meta`.
5. Somente após validar as configurações, definir `WHATSAPP_SEND_ENABLED=true` e `WHATSAPP_SEND_RESPONSES=true`.
6. Executar um teste controlado e confirmar o `message_id` real e os status recebidos pelo webhook.

## Testes locais

Na pasta `backend`:

```powershell
.\venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8010
```

Na raiz do projeto:

```powershell
.\backend\venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
.\backend\venv\Scripts\python.exe -m py_compile backend\main.py backend\services\gemini_service.py
```

Os testes automatizados usam mocks para Meta, Gemini, SMTP e Supabase. Eles não validam a liberação real da conta, entrega de mensagens, credenciais reais, rede externa ou configuração efetiva do painel da Meta.
