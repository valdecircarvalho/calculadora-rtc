# Contribuindo

Obrigado pelo interesse! Este projeto é um **empacotamento independente e não oficial** das calculadoras da Receita Federal do Brasil. Toda contribuição é bem-vinda — código, documentação, testes, tradução ou simplesmente um issue bem descrito.

Antes de começar, leia o [README](README.md) e o [CREDITS](CREDITS.md). Se você quiser reportar um erro **na regra tributária em si**, abra uma issue no repositório oficial correspondente (links em [Upstream](#upstream)); aqui tratamos apenas do empacotamento, do servidor MCP e da documentação.

## Regras básicas

- **Não abra PRs nos repos oficiais.** Os três `CONTRIBUTING.md` da Receita Federal dizem explicitamente que PRs externos não são aceitos e serão fechados sem mesclagem. Use Issues/Discussions lá.
- **Não versionar `upstream/` nem `output/`.** São diretórios gerados. O código oficial é baixado em commits fixados por `scripts/fetch-upstream.sh`; PDFs ficam em `output/`.
- **Não reimplementar regras tributárias no MCP.** O adaptador apenas traduz chamadas MCP em HTTP. Qualquer lógica de cálculo deve vir das APIs oficiais — ver [`docs/03-abordagem-mcp.md`](docs/03-abordagem-mcp.md).
- **Dinheiro é string.** Nunca converter valores monetários para `number`/float; `"222.00"` deve continuar `"222.00"`.
- **Não logar XML nem PDF.** Dados fiscais são sensíveis.
- **Mudanças no comportamento precisam de teste** (golden HTTP e/ou MCP) e de uma linha no [`CHANGELOG.md`](CHANGELOG.md).

## Setup (qualquer sistema operacional)

Você **não precisa** de Java, Go, Python, Maven ou Node.js — apenas Docker e Git.

```bash
git clone https://github.com/valdecircarvalho/calculadora-rtc.git
cd calculadora-rtc
./scripts/fetch-upstream.sh
docker build -f docker/Dockerfile.rtc-db -t rtc-db:local .
mkdir -p output
docker compose -f compose/docker-compose.yml up -d --build --wait
```

No Windows, use PowerShell:

```powershell
git clone https://github.com/valdecircarvalho/calculadora-rtc.git
cd calculadora-rtc
bash ./scripts/fetch-upstream.sh
docker build -f docker/Dockerfile.rtc-db -t rtc-db:local .
New-Item -ItemType Directory -Force output
docker compose -f compose/docker-compose.yml up -d --build --wait
```

> [!TIP]
> O `git bash` incluído no Git for Windows roda os scripts `.sh`. Se preferir WSL, rode tudo dentro dele e mantenha o clone em `/home/...` (não em `/mnt/c/...`) para evitar problemas de filesystem e permissões.

Rodando os testes:

```bash
./scripts/smoke-tests.sh   # golden cases HTTP (regime, Simples, DANFSe)
./scripts/mcp-tests.sh     # tools/list e chamada simples via stdio e HTTP
```

No Windows: `bash ./scripts/smoke-tests.sh` e `bash ./scripts/mcp-tests.sh`.

Para encerrar e limpar: `docker compose -f compose/docker-compose.yml down -v`.

## Fluxo de trabalho

1. Abra uma issue antes de mudanças grandes, para alinhar a abordagem.
2. Crie um branch a partir de `main`: `git checkout -b minha-mudanca`.
3. Faça commits pequenos e com mensagens no imperativo (`Adiciona tool X`, `Corrige healthcheck`).
4. Rode os testes localmente e confirme que a CI está verde.
5. Abra o PR descrevendo **o que mudou, por quê e como testar**. Marque a issue relacionada.
6. Atualize o `CHANGELOG.md` em `[Unreleased]`.

A CI (`.github/workflows/ci.yml`) roda build + smoke tests em todo push e PR. Ela não depende de imagem publicada: gera `rtc-db:local` a partir do `fetch-upstream.sh`.

## Convenções de código

- **Python (`mcp/server.py`)**: Pydantic para schemas, `httpx.AsyncClient` com timeout, uma tool por arquivo lógico (hoje tudo em `server.py` por simplicidade). Ruff/black são bem-vindos, mas não obrigatórios enquanto não houver config no repo.
- **Dockerfiles**: pinar versões de imagem, usar multi-stage quando houver build (Java/Go) e evitar `latest`.
- **Compose**: não publicar portas além das necessárias; healthchecks antes de `depends_on: service_healthy`.
- **Docs**: em português, com links relativos e exemplos copiáveis. Evite registrar histórico de conversa — use o `CHANGELOG.md` para mudanças.

## Upstream

Os commits fixados hoje são:

| Repositório | Commit |
|---|---|
| `calculadora-rtc-regime-regular` | `0d4b073da96db8d015e50736d1552bbc7623224e` |
| `calculadora-rtc-simples-nacional` | `a926d5a76095ac0295a6612a9a54db7ffead2396` |
| `calculadora-rtc-gerador-danfse` | `8d79e6b2f7fad6375340afcb51c85ed370c64a14` |

Para atualizar:

1. Edite as variáveis `*_SHA` em `scripts/fetch-upstream.sh` (ou passe por variável de ambiente para testar).
2. Rode `./scripts/fetch-upstream.sh` e **recrie a imagem do banco**: `docker build -f docker/Dockerfile.rtc-db -t rtc-db:local .` (novas migrações Flyway só entram na rebuild).
3. Suba os serviços com `--build` e rode os smoke tests. Se um golden mudou, confirme no changelog do repos oficial que é mudança de regra legítima antes de aceitar.
4. Atualize a tabela acima, o `CHANGELOG.md` (seção `Upstream`) e a versão do pacote.

> [!IMPORTANT]
> Nunca use `main` dos repos oficiais sem fixar o SHA. Um `docker build` reprodutível é a garantia de que o mesmo resultado será obtido em Mac, Linux, Windows e na CI.

## Reportando bugs

Use os templates de issue. Inclua sempre:

- Sistema operacional e versão do Docker (`docker version`, `docker compose version`);
- Comando exato executado e saída completa (com `docker compose logs --tail=200` se aplicável);
- Versões retornadas por `status_rtc` (`X-CALC-APP-VERSION` e `X-CALC-DB-VERSION`);
- Partners mínimo para reproduzir (sem CNPJ/CPF reais — use dados fictícios).

## Licença

Ao contribuir, você concorda que seu código seja licenciado sob a MIT deste projeto ([LICENSE](LICENSE)). O código upstream baixado continua sob a MIT © 2026 Receita Federal do Brasil, conforme [CREDITS.md](CREDITS.md).
