# Changelog

Todas as mudanças notáveis neste projeto são documentadas aqui.
O formato segue [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e o projeto adota [SemVer](https://semver.org/lang/pt-BR/).

As versões marcam **mudanças no empacotamento e no adaptador MCP**, não nas calculadoras oficiais. Quando o código upstream avança, a versão do pacote é incrementada e o novo commit fixado é registrado na seção `Upstream`.

> [!NOTE]
> O projeto não é oficial e não modifica os repos da Receita Federal. As versões das calculadoras em si são expostas em tempo de execução pelos headers `X-CALC-APP-VERSION` e `X-CALC-DB-VERSION` (`status_rtc`).

## [Unreleased]

### Adicionado

- Página institucional do projeto publicada no GitHub Pages a partir de `docs/index.html` (fonte: branch `main`, pasta `/docs`), com `.nojekyll` para servir o HTML exatamente como escrito. Endereço: [valdecir.com/calculadora-rtc](https://valdecir.com/calculadora-rtc/) (alias `valdecircarvalho.github.io/calculadora-rtc`). A página explica o projeto, a motivação "tudo é Docker", a arquitetura, os transportes e tools do MCP, o quick start, a validação e as licenças — e aponta para este repositório.

### Alterado

- Servidor MCP migrado do SDK v1 (`FastMCP`, `mcp>=1.20,<2`) para o SDK v2 (`mcp==2.3.0`, `MCPServer`), acompanhando a revisão oficial [`2026-07-28`](https://modelcontextprotocol.io/docs/2026-07-28/getting-started/intro).
- `host`/`port` agora são passados em `mcp.run(transport="streamable-http", ...)`; `custom_route("/health")` segue registrando `GET /health`.
- `stateless_http=True` no modo HTTP: sem sessões também para clientes antigos; as tools não fazem callbacks para o cliente.
- `pydantic` passou a exigir `>=2.12`; `httpx` segue explícito (`>=0.28,<1`) porque o adaptador o usa para chamar as APIs RTC — o SDK v2 usa `httpx2` internamente.
- `scripts/mcp-tests.sh` usa `Client` do SDK v2 e valida `protocol_version=2026-07-28`, `server/discover`, `ttlMs`/`cacheScope`, `resultType`, `_meta` do servidor, 7 tools, 4 resources, chamada moderna, cliente legado `2025-11-25` e stdio.
- Healthcheck do Compose passou a consultar `GET /health` (custom_route do SDK v2) em vez de apenas abrir a porta via TCP.

### Documentado

- `README.md`, `mcp/README.md`, `docs/03-abordagem-mcp.md` e `docs/04-roadmap-e-decisoes.md` atualizados para SDK v2/spec `2026-07-28`; exemplos de cliente Python trocados de `ClientSession`/`streamablehttp_client` para `Client`; catálogo de tools corrigido para os argumentos reais.
- `mcp/README.md` ganhou tabela de protocolo/versões; `docs/03-abordagem-mcp.md` registra o contrato real de `gerar_danfse` (`arquivo`/`size_bytes`/`pdf_base64`) e a validação com cliente legado.
- `docs/05-publicacao-e-contribuicao.md` registra as issues abertas nos três repos oficiais — regime [#30](https://github.com/ReceitaFederal/calculadora-rtc-regime-regular/issues/30), simples [#14](https://github.com/ReceitaFederal/calculadora-rtc-simples-nacional/issues/14) e DANFSe [#17](https://github.com/ReceitaFederal/calculadora-rtc-gerador-danfse/issues/17) — com recados específicos por projeto, sem PRs externos.
- `README.md`: links diretos para os três repositórios oficiais no aviso de não-afiliação, na tabela de toolchains e na tabela de SHAs fixados.
- `docs/06-analise-de-publicacao-e-frontend.md`: consolida a análise sobre publicação em servidor (VPS + Compose + proxy + GHCR), a ausência de front-end nos repos oficiais e o custo/benefício de criar um, os contratos das 7 tools, o mapa de dados sensíveis (principalmente XML de NFS-e com CNPJ/CPF) e o hardening mínimo antes de expor o serviço. **Decisão registrada:** não avançar com publicação em produção nem com front-end; manter o projeto como está (Docker local + GitHub Pages), conforme `docs/04-roadmap-e-decisoes.md` (D8).

### Manutenção

- Atualizado `actions/checkout` de v4 para v7 via Dependabot (PR #1), eliminando o aviso de Node.js 20 deprecado na CI.

## [0.2.0] - 2026-11-30

### Corrigido

- CI: removido `docker/setup-buildx-action@v3`, que criava um builder `docker-container` isolado e não enxergava a imagem local `rtc-db:local` usada por `COPY --from` (erro `pull access denied`).

### Adicionado

- `scripts/upstream.env` como fonte única dos SHAs fixados, usada por `fetch-upstream.sh` e pelo novo `check-upstream.sh`.
- Workflow semanal `upstream-watch.yml`: compara os SHAs com o HEAD oficial e abre uma issue (label `upstream`) quando há novidade, sem atualizar automaticamente.
- Aviso não bloqueante de upstream novo na CI.
- Issue templates (bug, docker, upstream), `CODEOWNERS` e Dependabot para GitHub Actions.
- `CONTRIBUTING.md` com setup em Mac/Linux/Windows, convenções, fluxo de PR e checklist de bump do upstream.

### Documentado

- `README.md` reformulado: motivação "tudo é Docker", arquitetura, pré-requisitos reais, quick start para macOS/Linux/Windows, tabela de portas, tools do MCP, estado de validação e links.

- `mcp/README.md` ampliado: transportes stdio e streamable-http, exemplos de configuração para Claude Desktop em macOS, Linux e Windows, e tabela completa das 7 tools.
- `docs/03-abordagem-mcp.md`: contrato de retorno de `gerar_danfse` corrigido para `caminho`/`bytes` e orientação de bind mount no Windows.
- `CHANGELOG.md` criado com a versão `0.1.0` e os commits fixados de origem.

## [0.1.0] - 2026-11-29

### Adicionado

- Quatro Dockerfiles em `docker/`: banco SQLite (Flyway), regime geral (Java 21), Simples Nacional (Java 21), DANFSe (Go 1.27) e servidor MCP (Python 3.14/FastMCP).
- `compose/docker-compose.yml` com os serviços `rtc-db`, `rtc-regime` (`:18080`, health `:19101`), `rtc-simples` (`:18082`, health `:19103`), `rtc-danfse` (`:18090`) e `rtc-mcp` (`:18000`), todos com healthcheck e restart policy.
- Banco SQLite único gerado uma vez em `rtc-db:local` (74 migrações Flyway, até `V0074`) e copiado somente leitura para as duas APIs Java, eliminando divergência de base.
- Servidor MCP com 7 tools: `calcular_rtc_regime_geral_com_observabilidade`, `calcular_rtc_regime_geral`, `calcular_simples_nacional`, `listar_atividades_simples_nacional`, `gerar_danfse`, `consultar_erro_rtc` e `status_rtc`, além de 4 resources de exemplo.
- Transportes MCP **stdio** e **streamable-http** no mesmo container, com `/health` no modo HTTP.
- PDFs do DANFSe salvos em `output/` com nome sanitizado, checksum SHA-256 e base64 opcional (`incluir_base64=true`) para evitar payloads desnecessários nos agentes.
- Valores monetários preservados como string (`"222.00"`) e metadados `X-CALC-APP-VERSION` / `X-CALC-DB-VERSION` repassados ao agente.
- Scripts `fetch-upstream.sh` (download em commits fixados), `smoke-tests.sh` (golden cases HTTP) e `mcp-tests.sh` (stdio + HTTP).
- CI GitHub Actions: build das imagens, subida dos serviços, smoke tests HTTP e MCP e logs em caso de falha.
- `LICENSE` MIT própria do adaptador e `CREDITS.md` com a atribuição MIT © 2026 Receita Federal do Brasil.
- Issue templates para bug, dockering e atualização de upstream; `CODEOWNERS`.
- Documentação de análise, arquitetura, abordagem MCP, roadmap/decisões e publicação/contribuição em `docs/`.

### Upstream (commits fixados)

| Repositório | Commit |
|---|---|
| `ReceitaFederalDoBrasil/calculadora-rtc-regime-regular` | `0d4b073da96db8d015e50736d1552bbc7623224e` |
| `ReceitaFederalDoBrasil/calculadora-rtc-simples-nacional` | `a926d5a76095ac0295a6612a9a54db7ffead2396` |
| `ReceitaFederalDoBrasil/calculadora-rtc-danfse` | `8d79e6b2f7fad6375340afcb51c85ed370c64a14` |

### Notas de validação

- 74 migrações aplicadas; `rtc-db:local` com ~5,5 MB.
- Golden regime geral: `vBC=200.00`, `vCBS=1.80`.
- Golden Simples Nacional: `vCBSSN=222.00`, `vIBSSN=3.00`, `totalItem=225.00`.
- DANFSe: PDF de 78.143 bytes gerado e validado.
- MCP: lista de tools e chamadas validadas por `scripts/mcp-tests.sh` nos dois transportes.

[Unreleased]: https://github.com/valdecircarvalho/calculadora-rtc/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/valdecircarvalho/calculadora-rtc/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/valdecircarvalho/calculadora-rtc/releases/tag/v0.1.0
