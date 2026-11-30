# calculadora-rtc — Docker + MCP para as calculadoras RTC

[![CI](https://github.com/valdecircarvalho/calculadora-rtc/actions/workflows/ci.yml/badge.svg)](https://github.com/valdecircarvalho/calculadora-rtc/actions/workflows/ci.yml)

Estudo e proposta para consumir as três calculadoras da Receita Federal **sem instalar Java/Go no Mac** e **sem exigir que agentes de IA entendam as APIs diretamente**.

Repositórios analisados (clones feitos em 29/11/2026):

| Repositório | Natureza | Toolchain | Porta HTTP |
|---|---|---|---|
| `calculadora-rtc-regime-regular` | API Spring Boot (regime geral) | JDK 25 + Maven | 8080 (+ 9101 actuator) |
| `calculadora-rtc-simples-nacional` | API Spring Boot (Simples Nacional) | JDK 25 + Maven | 8082 (+ 9103 actuator) |
| `calculadora-rtc-gerador-danfse` | Serviço Go + lib WASM (PDF a partir de XML NFS-e) | Go 1.27 | 8080 |

## Índice

- [`docs/01-analise-dos-repositorios.md`](docs/01-analise-dos-repositorios.md) — o que cada repo faz, contratos de entrada/saída, pré-requisitos e armadilhas.
- [`docs/02-abordagem-docker.md`](docs/02-abordagem-docker.md) — arquitetura de containers, Dockerfiles, Compose, comandos no Mac (Intel/Apple Silicon).
- [`docs/03-abordagem-mcp.md`](docs/03-abordagem-mcp.md) — servidor MCP, catálogo de tools, esquemas, transportes, segurança e testes.
- [`docs/04-roadmap-e-decisoes.md`](docs/04-roadmap-e-decisoes.md) — fases, riscos e decisões que precisam da sua confirmação.

Esqueletos concretos (proposta, ponto de partida — **não validados integralmente aqui**):

- `scripts/fetch-upstream.sh` — traz os três repos com commits fixados.
- `docker/Dockerfile.rtc-db`, `Dockerfile.regime-regular`, `Dockerfile.simples-nacional`, `Dockerfile.danfse`, `Dockerfile.mcp`.
- `compose/docker-compose.yml` — sobe os 3 serviços + MCP.
- `mcp/server.py` — servidor FastMCP com as tools propostas.

## Resumo executivo

1. **Docker é viável e é o caminho recomendado.** As duas calculadoras Java exigem JDK 25 (não 17/21) e um banco SQLite gerado por Flyway; o gerador DANFSe é Go e não precisa de banco. O Docker resolve isso sem tocar no seu Mac. Imagens base (`eclipse-temurin:25-*`, `golang:1.27.1`) foram confirmadas como multi-arch amd64/arm64.
2. **O banco é o ponto crítico.** `calculadora-rtc-simples-nacional` **não contém** o SQL: ele vem do repo `regime-regular`. A proposta gera o `.db` uma única vez numa imagem `rtc-db:local` e o copia, somente leitura, para as duas APIs.
3. **MCP deve ser um adaptativo fino, não um reescritor das regras.** Um único servidor MCP (Python FastMCP) faz proxy HTTP para os três serviços, preservando valores monetários como **string**, headers de versão/aviso e erros estruturados (`code`/`pointer`). Isso evita duplicar a lógica tributária e acompanha atualizações dos repos oficiais.
4. **Cuidado com o contexto do agente:** usar o endpoint de *observabilidade* (erros por item, HTTP 200) em vez do endpoint estrito; e **não** devolver PDF em base64 por padrão — salvar em volume e devolver caminho + hash.

## Estado da validação — Fase 1 concluída

Tudo abaixo foi **executado com sucesso** neste ambiente (Docker 29.10, Linux amd64; nenhum Java/Go/Python de aplicação instalado no host):

- `rtc-db:local`: 74 migrações Flyway aplicadas, `integrity_check = ok`, SQLite de 5,5 MB.
- `rtc-regime:local`, `rtc-simples:local`, `rtc-danfse:local`, `rtc-mcp:local`: builds OK; os 4 containers ficam `healthy`.
- Golden tests via HTTP: regime geral (`vBC=200.00`, `vCBS=1.80`), Simples Nacional (`vCBSSN=222.00`, `vIBSSN=3.00`, `totalItem=225.00`) e DANFSe (PDF de 78.143 bytes, 1 página).
- MCP: 7 tools listadas; chamada real ao regime geral devolveu os valores golden e os headers `X-CALC-APP-VERSION: 1.7.3` / `X-CALC-DB-VERSION: V0074`; `gerar_danfse` gravou o PDF em `output/danfse.pdf` com SHA-256; **stdio e streamable-http** funcionaram.

Repita localmente com `./scripts/smoke-tests.sh` e `./scripts/mcp-tests.sh` (com o Compose rodando). O mesmo conjunto roda automaticamente no GitHub Actions em cada push/PR — veja `.github/workflows/ci.yml`.

> Não foi possível testar em Apple Silicon aqui (host é amd64), mas os manifests arm64 das imagens base foram confirmados e o Dockerfile do DANFSe usa `TARGETARCH`.

## Publicando e contribuindo de volta

Os três repos oficiais **não aceitam Pull Requests externos** (os `CONTRIBUTING.md`
são explícitos: PRs serão fechados sem mesclagem). O caminho recomendado é:

1. Este projeto está publicado como repositório **independente** em
   [github.com/valdecircarvalho/calculadora-rtc](https://github.com/valdecircarvalho/calculadora-rtc),
   com `LICENSE`, [`CREDITS.md`](CREDITS.md) e aviso de não afiliação.
2. Não versionar `upstream/` nem `output/` — já estão no `.gitignore`.
3. Comentar nas **Issues/Discussions** oficiais com o link para o seu repo:
   - `simples-nacional` [issue #13 — "Aplicação Dockerizada"](https://github.com/ReceitaFederal/calculadora-rtc-simples-nacional/issues/13) (já existe; não abra duplicata) e [issue #5](https://github.com/ReceitaFederal/calculadora-rtc-simples-nacional/issues/5) (README aponta para `flyway/` inexistente).
   - `regime-regular`: sugerir Dockerfile/DB oficial via Issue ou Discussion.
   - `gerador-danfse`: sugerir corrigir o `GOARCH=amd64` fixo no Dockerfile.

Detalhes e modelos de texto em [`docs/05-publicacao-e-contribuicao.md`](docs/05-publicacao-e-contribuicao.md).

## Próximo passo

Fase 2/3 do [`docs/04-roadmap-e-decisoes.md`](docs/04-roadmap-e-decisoes.md): golden tests automatizados do MCP e publicação segura do transporte HTTP (reverse proxy + autenticação). Decisões já confirmadas: Python FastMCP, stdio **e** HTTP, PDF em arquivo + hash.
