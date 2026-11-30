# calculadora-rtc

[![CI](https://github.com/valdecircarvalho/calculadora-rtc/actions/workflows/ci.yml/badge.svg)](https://github.com/valdecircarvalho/calculadora-rtc/actions/workflows/ci.yml)
[![Acompanhar upstream](https://github.com/valdecircarvalho/calculadora-rtc/actions/workflows/upstream-watch.yml/badge.svg)](https://github.com/valdecircarvalho/calculadora-rtc/actions/workflows/upstream-watch.yml)
[![License: MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-blue.svg)](LICENSE)
[![Página do projeto](https://img.shields.io/badge/site-GitHub%20Pages-34d399.svg)](https://valdecir.com/calculadora-rtc/)

**As três calculadoras oficiais da Reforma Tributária rodando em Docker em qualquer sistema — com um servidor MCP pronto para agentes de IA.**

🌐 **Página do projeto:** [valdecir.com/calculadora-rtc](https://valdecir.com/calculadora-rtc/) (alias: [valdecircarvalho.github.io/calculadora-rtc](https://valdecircarvalho.github.io/calculadora-rtc/)).

> [!WARNING]
> Projeto **independente e não oficial**. Não é afiliado à Receita Federal do Brasil. As calculadoras oficiais continuam em [calculadora-rtc-regime-regular](https://github.com/ReceitaFederal/calculadora-rtc-regime-regular), [calculadora-rtc-simples-nacional](https://github.com/ReceitaFederal/calculadora-rtc-simples-nacional) e [calculadora-rtc-gerador-danfse](https://github.com/ReceitaFederal/calculadora-rtc-gerador-danfse); a atribuição completa está em [`CREDITS.md`](CREDITS.md). Aqui só empacotamos e expomos as APIs. Consulte sempre os repos oficiais para uso em produção.

## Por que este projeto existe

A motivação é simples: **tudo deve ser Docker**.

As calculadoras oficiais são excelentes, mas exigem do usuário final um ambiente de desenvolvimento completo:

| Repositório oficial | Toolchain exigida | Banco |
|---|---|---|
| [`calculadora-rtc-regime-regular`](https://github.com/ReceitaFederal/calculadora-rtc-regime-regular) | JDK 25 + Maven (Spring Boot) | SQLite gerado por Flyway, **não versionado** |
| [`calculadora-rtc-simples-nacional`](https://github.com/ReceitaFederal/calculadora-rtc-simples-nacional) | JDK 25 + Maven (Spring Boot) | O SQL vem do repo do regime geral — não está aqui |
| [`calculadora-rtc-gerador-danfse`](https://github.com/ReceitaFederal/calculadora-rtc-gerador-danfse) | Go 1.27 + lib WASM | Nenhum |

Em um Mac (Intel ou Apple Silicon), instalar JDK 25, Maven e Go só para calcular um CBS/IBS é improdutivo. Em Windows, então, a coisa piora. E, para um agente de IA, as três APIs têm contratos diferentes — o agente precisa saber endpoint, autenticação, limites e como interpretar avisos de dados simulados.

Este projeto resolve os dois problemas:

1. **Um `docker compose up`** sobe tudo: banco SQLite já migrado, as duas APIs Java e o gerador de DANFSe. Sem Java, Go, Maven, Python ou Node no host — Mac, Linux e Windows.
2. **Um servidor MCP** com 7 tools e um vocabulário único (`calcular_*`, `listar_*`, `gerar_*`, `consultar_*`, `status_*`) que o agente descobre automaticamente. Ele é um *adaptador fino*: não reimplementa nenhuma regra tributária, apenas traduz chamadas MCP em HTTP para os containers oficiais.

O resultado é reproduzível: os repos oficiais são baixados em **commits fixados** e a CI valida os mesmos golden cases em todo push.

## Arquitetura

```text
                         seu computador (macOS / Linux / Windows)
  ┌──────────────────────────────────────────────────────────────────────┐
  │  Agente (Claude, ChatGPT, Gemini, Cursor...)                         │
  │     │ stdio (docker run -i)        │ HTTP http://localhost:18000/mcp  │
  └─────┼──────────────────────────────┼──────────────────────────────────┘
        │                              │
  ┌─────▼──────────────────────────────▼──────────────────────────────────┐
  │  Docker Compose · rede calculadora-rtc_default                       │
  │                                                                      │
  │  rtc-mcp:18000 ──┬──> rtc-regime:8080   (regime geral, :19101 health) │
  │                  ├──> rtc-simples:8082  (Simples Nacional, :19103)    │
  │                  └──> rtc-danfse:8080   (PDF a partir de XML NFS-e)   │
  │                                                                      │
  │  rtc-db:local (imagem de build) ──copia .db somente leitura──> Java   │
  │  output/ ────────────── PDFs gerados (volume compartilhado)           │
  └──────────────────────────────────────────────────────────────────────┘
```

Decisões que importam:

- **Um único banco.** `rtc-db:local` roda as 74 migrações Flyway uma vez e o `.db` é copiado em modo `ro` para as duas APIs Java. Sem isso, cada app geraria sua própria base e os resultados divergiriam. O `calculadora-rtc-simples-nacional` não contém o SQL das migrações — ele depende do repo do regime geral.
- **MCP fino.** Valores monetários continuam sendo strings (`"222.00"`), os headers `X-CALC-APP-VERSION` / `X-CALC-DB-VERSION` e o aviso de dados simulados são repassados ao agente, e erros estruturados (`code`/`pointer`) não são achatados. Ver [`docs/03-abordagem-mcp.md`](docs/03-abordagem-mcp.md).
- **MCP na revisão atual.** O adaptador usa o SDK Python v2 e a spec [2026-07-28](https://modelcontextprotocol.io/docs/2026-07-28/getting-started/intro): `server/discover`, identidade no `_meta`, respostas sem sessão no caminho moderno e compatibilidade com clientes `2025-11-25`.
- **PDF não vai no contexto por padrão.** `gerar_danfse` salva o arquivo em `output/`, devolve caminho + tamanho + SHA-256 e só inclui base64 quando `incluir_base64=true`.
- **Observabilidade primeiro.** A tool principal usa o endpoint de observabilidade ( HTTP 200 com erro por item) em vez do endpoint estrito, para um lote com um item inválido não derrubar os demais.

## Pré-requisitos

Só dois:

- [Docker Engine](https://docs.docker.com/engine/install/) ou [Docker Desktop](https://www.docker.com/products/docker-desktop/) **com Compose v2** (`docker compose version`).
- [Git](https://git-scm.com/) e `curl` + `bash` para o script de download (no Windows, o Git for Windows já traz o Git Bash).

Não instale JDK, Maven, Go, Python nem Node.js. As imagens base são multi-arch (amd64/arm64), então funciona em Intel, Apple Silicon e Windows amd64.

> [!NOTE]
> O build do banco usa `curl` **dentro da imagem**, não no seu host. O host precisa apenas de `git` (ou `curl` para o `check-upstream.sh`).

## Quick start

### macOS e Linux

```bash
git clone https://github.com/valdecircarvalho/calculadora-rtc.git
cd calculadora-rtc

# 1. traz os 3 repos oficiais em commits fixados (nada de Java/Go no host)
./scripts/fetch-upstream.sh

# 2. gera o SQLite com as migrações Flyway
docker build -f docker/Dockerfile.rtc-db -t rtc-db:local .

# 3. sobe os 4 serviços
mkdir -p output
docker compose -f compose/docker-compose.yml up -d --build --wait

# 4. valida
./scripts/smoke-tests.sh
./scripts/mcp-tests.sh
```

### Windows (PowerShell)

```powershell
git clone https://github.com/valdecircarvalho/calculadora-rtc.git
cd calculadora-rtc

bash ./scripts/fetch-upstream.sh
docker build -f docker/Dockerfile.rtc-db -t rtc-db:local .
New-Item -ItemType Directory -Force output
docker compose -f compose/docker-compose.yml up -d --build --wait

bash ./scripts/smoke-tests.sh
bash ./scripts/mcp-tests.sh
```

Se o Docker Desktop estiver com WSL2, o Clone pode ficar em `/home/...` dentro do WSL (recomendado) **ou** em `C:\...` com o Docker Desktop acessando o drive — ambos funcionam, desde que o compose seja executado no mesmo contexto. Evite misturar: rodar o compose no WSL com o projeto em `/mnt/c/...` costuma causar problemas de permissão e lentidão.

Para parar e limpar volumes: `docker compose -f compose/docker-compose.yml down -v`.

### Portas publicadas

| Serviço | Porta no host | Uso |
|---|---|---|
| `rtc-mcp` | `18000` | MCP streamable HTTP em `/mcp`, health em `/health` |
| `rtc-regime` | `18080` | API do regime geral (`/api/...`) |
| `rtc-regime` | `19101` | health/métricas do regime geral |
| `rtc-simples` | `18082` | API do Simples Nacional |
| `rtc-simples` | `19103` | health/métricas do Simples Nacional |
| `rtc-danfse` | `18090` | geração de PDF |

> [!IMPORTANT]
> As portas são mapeadas para `localhost`. O endpoint MCP **não tem autenticação**: não exponha a `18000` na internet. Para acesso remoto, use reverse proxy HTTPS com token/OAuth e rate limit.

## Usando o MCP

O servidor implementa a revisão [2026-07-28](https://modelcontextprotocol.io/docs/2026-07-28/getting-started/intro) do protocolo com o SDK Python v2 (`MCPServer`). Isso significa `server/discover` no lugar do `initialize`, identidade do servidor no `_meta`, listas cacheáveis com `ttlMs`/`cacheScope` e as tools usam cabeçalhos `Mcp-Method`/`Mcp-Name` no HTTP. Clientes mais antigos (`2025-11-25`) continuam conectando no mesmo endpoint.

Há dois transportes, com as **mesmas tools**:

| Transporte | Para quem | Como usar |
|---|---|---|
| **stdio** | Claude Desktop, Claude Code, Cursor, clientes locais | O cliente inicia `docker run -i --network calculadora-rtc_default ... rtc-mcp:local`. Veja [`mcp/README.md`](mcp/README.md#stdio-claude-desktop--claude-code) para o JSON de configuração em macOS, Linux e Windows. |
| **streamable HTTP** | ChatGPT, Gemini, integrações e testes | Já está no Compose: `http://localhost:18000/mcp` (health: `http://localhost:18000/health`). |

### Tools disponíveis

| Tool | Finalidade |
|---|---|
| `calcular_rtc_regime_geral_com_observabilidade` | **Recomendada.** Calcula CBS/IBS com rastro de execução; erro por item não derruba o lote |
| `calcular_rtc_regime_geral` | Cálculo estrito no endpoint de produção (validação total) |
| `calcular_simples_nacional` | Calcula CBS/IBS do Simples Nacional com alíquotas informadas |
| `listar_atividades_simples_nacional` | Descobre códigos `cAtivSN` vigentes para uma data |
| `gerar_danfse` | Gera PDF a partir de XML de NFS-e; salva em `output/` e devolve SHA-256 |
| `consultar_erro_rtc` | Traduz códigos `REG-*` / `VSN-*` para linguagem simples |
| `status_rtc` | Saúde das três APIs e versões da app/db em uso |

Payloads completos, esquemas e formato de retorno: [`docs/03-abordagem-mcp.md`](docs/03-abordagem-mcp.md#33-catálogo-de-tools) e [`mcp/README.md`](mcp/README.md#tools-disponíveis). Recursos de exemplo (`rtc://regime-geral/exemplo`, `rtc://simples-nacional/exemplo`, `rtc://danfse/exemplo-xml`, `rtc://notas-importantes`) também estão disponíveis.

## Estado e validação

Tudo abaixo foi executado com sucesso em Docker Linux amd64 e é repetido pela CI em todo push/PR:

- `rtc-db:local`: 74 migrações Flyway até `V0074`, `integrity_check = ok`, SQLite de ~5,5 MB.
- Quatro containers `healthy`.
- Golden regime geral: `vBC=200.00`, `vCBS=1.80`.
- Golden Simples Nacional: `vCBSSN=222.00`, `vIBSSN=3.00`, `totalItem=225.00`.
- DANFSe: PDF de 78.143 bytes, 1 página.
- MCP: 7 tools e 4 resources listados e chamadas reais via **stdio e streamable-http**, com `protocol_version=2026-07-28`, `server/discover`, `_meta` do servidor, cliente legado `2025-11-25` OK e headers `X-CALC-APP-VERSION: 1.7.3` / `X-CALC-DB-VERSION: V0074`.

> [!NOTE]
> O host de desenvolvimento é amd64. Não foi possível executar os testes em Apple Silicon ou Windows aqui, mas as imagens base publicam manifests arm64 e o Dockerfile do DANFSe usa `ARG TARGETOS/TARGETARCH`. Se você testou em algum desses ambientes, abra uma issue com `docker version` e o resultado — isso ajuda muito.

## Acompanhando os repos originais

Os SHAs fixados vivem em [`scripts/upstream.env`](scripts/upstream.env) e são usados tanto pelo download quanto pela verificação:

| Repositório | Commit fixado |
|---|---|
| [`calculadora-rtc-regime-regular`](https://github.com/ReceitaFederal/calculadora-rtc-regime-regular) | `0d4b073da96db8d015e50736d1552bbc7623224e` |
| [`calculadora-rtc-simples-nacional`](https://github.com/ReceitaFederal/calculadora-rtc-simples-nacional) | `a926d5a76095ac0295a6612a9a54db7ffead2396` |
| [`calculadora-rtc-gerador-danfse`](https://github.com/ReceitaFederal/calculadora-rtc-gerador-danfse) | `8d79e6b2f7fad6375340afcb51c85ed370c64a14` |

O workflow [Acompanhar upstream](.github/workflows/upstream-watch.yml) roda toda segunda-feira (e pode ser disparado manualmente) comparando esses SHAs com o HEAD oficial. Se houver novidade, ele abre **uma** issue com label `upstream`, o diff de commits e o checklist de atualização. Rode `bash scripts/check-upstream.sh` para checar agora.

Também apresentamos o projeto nos repos oficiais por Issues (não PRs): [regime #30](https://github.com/ReceitaFederal/calculadora-rtc-regime-regular/issues/30), [simples #14](https://github.com/ReceitaFederal/calculadora-rtc-simples-nacional/issues/14) e [DANFSe #17](https://github.com/ReceitaFederal/calculadora-rtc-gerador-danfse/issues/17). Cada uma é específica para aquele projeto; o histórico e as regras de interação estão em [`docs/05-publicacao-e-contribuicao.md`](docs/05-publicacao-e-contribuicao.md#53-como-interagir-com-os-repos-oficiais).

O bump é manual e deliberado: mudança de regra tributária só é aceita depois de conferida no changelog oficial e nos golden tests. O passo a passo está em [`CONTRIBUTING.md#upstream`](CONTRIBUTING.md#upstream).

## Contribuindo

Leia [`CONTRIBUTING.md`](CONTRIBUTING.md). Resumo: abra uma issue para mudanças grandes, rode `smoke-tests.sh` e `mcp-tests.sh`, mantenha o `CHANGELOG.md` em dia e **nunca versione `upstream/` ou `output/`**.

Os repos oficiais **não aceitam Pull Requests externos** — os `CONTRIBUTING.md` são explícitos. Sugestões devem ir por Issues/Discussions lá. Já existe uma issue sobre dockerização no repo do Simples Nacional ([ #13](https://github.com/ReceitaFederal/calculadora-rtc-simples-nacional/issues/13)); não abra duplicatas. Modelos de comentário e estratégia em [`docs/05-publicacao-e-contribuicao.md`](docs/05-publicacao-e-contribuicao.md).

## Documentação

| Arquivo | Conteúdo |
|---|---|
| [`CHANGELOG.md`](CHANGELOG.md) | Histórico de versões, commits fixados e validação |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Setup, testes, convenções e processo de bump do upstream |
| [`CREDITS.md`](CREDITS.md) | Atribuição e licenças dos repos oficiais |
| [`mcp/README.md`](mcp/README.md) | Como rodar o MCP (stdio/HTTP) e configuração por sistema operacional |
| [`docs/01-analise-dos-repositorios.md`](docs/01-analise-dos-repositorios.md) | Contratos, pré-requisitos e armadilhas de cada repo |
| [`docs/02-abordagem-docker.md`](docs/02-abordagem-docker.md) | Dockerfiles, Compose e decisões de build |
| [`docs/03-abordagem-mcp.md`](docs/03-abordagem-mcp.md) | Arquitetura do adaptador, catálogo de tools, segurança |
| [`docs/04-roadmap-e-decisoes.md`](docs/04-roadmap-e-decisoes.md) | Roadmap, riscos e decisões registradas |
| [`docs/05-publicacao-e-contribuicao.md`](docs/05-publicacao-e-contribuicao.md) | Publicação, não-afiliação e interação com os repos oficiais |
| [`docs/06-analise-de-publicacao-e-frontend.md`](docs/06-analise-de-publicacao-e-frontend.md) | Análise de produção, viabilidade de front-end, dados sensíveis e hardening |

## Licença

O código de integração (Dockerfiles, Compose, servidor MCP, scripts e documentação) é [MIT](LICENSE). O código upstream baixado permanece sob MIT © 2026 Receita Federal do Brasil — veja [`CREDITS.md`](CREDITS.md). **Este projeto não é oficial nem afiliado à Receita Federal.**
