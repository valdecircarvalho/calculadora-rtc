# 4. Roadmap, riscos e decisões

## 4.1 Roadmap sugerido

| Fase | Escopo | Entrega | Esforço estimado |
|---|---|---|---|
| **0 — Decisões** | Confirmar linguagem do MCP, transporte, entrega do PDF, política de pin | **Concluído**: Python `MCPServer` (SDK v2, spec 2026-07-28), stdio + HTTP, PDF em arquivo | ✅ |
| **1 — Docker** | `fetch-upstream.sh`, `rtc-db`, 3 Dockerfiles, Compose, smoke tests | **Concluído e validado**: 4 imagens, 4 serviços healthy, golden tests OK | ✅ |
| **2 — MCP local** | Servidor `MCPServer` com 7 tools, resources, golden tests, config Claude Desktop | Servidor pronto e testado nos 2 transportes (2026-07-28 e legado 2025-11-25); faltam fixtures automatizados e config final do Claude Desktop | em curso |
| **3 — MCP remoto** | Reverse proxy, autenticação, rate limit | **Não priorizada**: decisão de 2026-11-30 de manter o projeto local (análise em `docs/06-analise-de-publicacao-e-frontend.md`) | — |
| **4 — Manutenção** | Atualização de commits com script de bump, CI de golden tests, monitoramento | Rotina de upstream sync | contínuo |

**Sequenciamento recomendado:** fazer Fase 1 primeiro mesmo que o interesse principal seja o MCP. O MCP depende dos serviços saudáveis, e a Fase 1 valida o ponto mais frágil (o banco SQLite).

## 4.2 Decisões em aberto

| # | Decisão | Recomendação | Impacto se diferente |
|---|---|---|---|
| D1 | Implementar agora ou manter só o estudo? | **Confirmado: implementar e validar Fase 1** | Concluído |
| D2 | Linguagem do MCP | **Confirmado: Python (`MCPServer` do SDK v2, spec 2026-07-28)** | Concluído |
| D3 | Transporte inicial | **Confirmado: stdio + HTTP desde já** | Porta 18000 publicada; requer proxy/auth antes de internet |
| D4 | Entrega do PDF | **Confirmado: arquivo em `/output` + hash**, base64 sob demanda | Concluído |
| D5 | Pin dos repos | Fixar SHAs atuais (`0d4b073`, `a926d5a`, `8d79e6b`) | Sem pin, um merge upstream pode mudar o DB e quebrar golden tests |
| D6 | Expor tools "estritas" além das de observabilidade | Sim, mas marcadas como "validação total" | Risco de o agente usar a estrita e perder erros por item |
| D7 | Serviço de versão offline | Manter default (falha tolerada) | Em rede fechada, adicionar mock local encurtaria o startup |
| D8 | Publicar em produção / criar front-end | **Decidido em 2026-11-30: não seguir.** Manter Docker local + GitHub Pages | Nenhuma ação de deploy ou UI; análise completa em `docs/06-analise-de-publicacao-e-frontend.md` |

## 4.3 Riscos consolidados

| Risco | Severidade | Mitigação |
|---|---|---|
| DB gerado a partir de repo diferente some/muda | Alta | SHA pinada + imagem `rtc-db:local` versionada com a SHA |
| JDK 25 indisponível em registrar novo build | Média | Base `eclipse-temurin:25-*` multi-arch confirmada |
| `x-warning-dados-simulados` ignorado pelo agente | Alta | Tool sempre inclui o aviso no texto de retorno |
| Perda de precisão por conversão decimal | Alta | Nenhuma conversão para float em nenhuma camada |
| Dados fiscais em logs do MCP | Alta | Logging desligado para tools; só `status_rtc` loga metadados |
| Contexto estourado por PDF/JSON grande | Média | Observabilidade + PDF em arquivo por padrão |
| MCP remoto sem autenticação | Alta | Reverse proxy com HTTPS + token/OAuth; nunca expor direto |
| Timeout em geração de PDF | Média | 120 s no `httpx`; serviço Go não tem `WriteTimeout` |
| Atualização do Flyway sem regenerar DB | Média | Script `bump-upstream.sh` (futuro) reconstrói `rtc-db` e roda golden tests |

## 4.4 Critérios de aceite sugeridos

**Fase 1:**

- `./scripts/fetch-upstream.sh` funciona num Mac limpo (apenas `git` + `curl` + Docker).
- `docker build -f docker/Dockerfile.rtc-db -t rtc-db:local .` produz imagem com o `.db`.
- `docker compose up -d --build` deixa os 4 serviços `healthy`.
- Golden mínimo do regime geral retorna `vCBS = "1.80"` via `curl`.
- XML mínimo do DANFSe gera PDF com `%PDF-` e 1 página.

**Fase 2:**

- As 7 tools aparecem no MCP Inspector (`npx @modelcontextprotocol/inspector`).
- Cliente MCP conecta via stdio usando apenas Docker (sem Python no host).
- Golden tests do MCP passam com os valores da §3.7.
- Nenhum log de tool contém CNPJ/CPF/XML/PDF.

## 4.5 Decisões respondidas

1. **Implementar e validar a Fase 1** — feito: builds, compose, health e golden tests.
2. **Python com `MCPServer`** — `mcp/server.py` migrado para o SDK v2 (`mcp==2.3.0`), implementando a spec `2026-07-28` e mantendo compatibilidade com clientes `2025-11-25`.
3. **stdio e HTTP desde já** — ambos os transportes validados; o modo HTTP ainda precisa de proxy/autenticação antes de exposição pública.
4. **PDF em arquivo + hash** — implementado; `incluir_base64=true` é opt-in.
5. **Publicação em produção e front-end** — decidido **não** implementar em 2026-11-30. A análise (viabilidade, custo, dados sensíveis e hardening) está registrada em `docs/06-analise-de-publicacao-e-frontend.md`; o projeto continua como uso local via Docker + página no GitHub Pages.
