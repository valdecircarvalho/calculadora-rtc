# 2. Abordagem 1 — Dockerizar as três calculadoras

## 2.1 Princípios

1. **Zero toolchain no host.** Nada de JDK, Maven, Go ou Task no Mac. Só Docker Desktop.
2. **Banco gerado uma vez, em imagem separada.** `rtc-db:local` contém apenas `/db/calculadora-pro.db`, construído com o Flyway do repo `regime-regular` em commit fixado. As duas APIs Java copiam esse arquivo no build (`COPY --from=rtc-db:local`) e o abrem em `mode=ro`.
3. **Commits fixados.** Os três repos entram em `upstream/` via `scripts/fetch-upstream.sh` com SHAs pinadas, para que o resultado seja reproduzível (o DB evolui independentemente do repo do Simples Nacional).
4. **Multi-arch real.** `ARG TARGETOS/TARGETARCH` no build do Go; base images Temurin já têm arm64. Nada de Rosetta.
5. **Portas de host sem conflito.** Cada serviço publica portas `18xxx` no Mac; as portas internas permanecem as oficiais.

## 2.2 Topologia

```
             Mac (Docker Desktop)
┌──────────────────────────────────────────────────────────────┐
│ rtc-mcp  :18000  (stdio para Claude Desktop / HTTP p/ remoto)│
│    │ httpx                                                   │
│    ├──> rtc-regime   :18080->8080  / actuator 19101->9101    │
│    │        └── DB somente-leitura (copiado de rtc-db:local)  │
│    ├──> rtc-simples  :18082->8082  / actuator 19103->9103    │
│    │        └── mesmo DB, somente-leitura                    │
│    └──> rtc-danfse   :18090->8080  (/health/live, /ready)    │
│             e volume ./output:/output para PDFs gerados      │
└──────────────────────────────────────────────────────────────┘
```

`rtc-db:local` é uma **imagem apenas de build** (não roda): ela é construída antes do `docker compose up`.

## 2.3 Comandos no Mac

```bash
cd calculadora-rtc

# 0) trazer os três repos com commits fixados
./scripts/fetch-upstream.sh

# 1) gerar a imagem que contém o banco (uma vez; refazer quando subir commit do Flyway)
DOCKER_BUILDKIT=1 docker build -f docker/Dockerfile.rtc-db -t rtc-db:local .

# 2) subir tudo
docker compose -f compose/docker-compose.yml up -d --build

# 3) smoke tests
curl -fsS http://localhost:19101/health            # regime geral
curl -fsS http://localhost:18082/api/versao        # simples nacional
curl -fsS http://localhost:18090/health/live       # danfse
curl -fsS http://localhost:18000/health            # MCP (se o SDK expor custom_route; o healthcheck do Compose usa TCP)

# 4) exemplo de cálculo
curl -sS -X POST http://localhost:18080/api/calculadora/observabilidade/regime-geral \
  -H 'Content-Type: application/json' \
  -d '{"id":"smoke","versao":"0.0.1","dhFatoGerador":"2026-01-01T09:50:05-03:00",
       "municipio":4314902,"itens":[{"numero":1,"ncm":"24021000","cst":"000",
       "cClassTrib":"000001","baseCalculo":200,"quantidade":1,"unidade":"VN"}]}'
```

Para atualizar: rode `fetch-upstream.sh` com novos SHAs, reconstrua `rtc-db:local` se o Flyway mudou, e `docker compose up -d --build`.

## 2.4 Dockerfiles propostos

Os arquivos estão em `docker/`. Resumo das escolhas:

### `Dockerfile.rtc-db`

- Builder `eclipse-temurin:25-jdk`; clona apenas o commit fixado do `regime-regular` com `git init + fetch --depth 1 + checkout FETCH_HEAD`.
- Roda `./mvnw -B -ntp flyway:migrate -Dflyway.configFiles=./flyway/flyway-pro.conf`.
- Estágio final `scratch` com **somente** o `.db`.

### `Dockerfile.regime-regular` / `Dockerfile.simples-nacional`

- Build: `eclipse-temurin:25-jdk` + cache mount do Maven (`--mount=type=cache,target=/root/.m2`).
- Runtime: `eclipse-temurin:25-jre` + `curl` para healthcheck, `SPRING_PROFILES_ACTIVE=offline`.
- `COPY --from=rtc-db:local /db/calculadora-pro.db /app/calculadora/db/calculadora-pro.db`.
- `JAVA_TOOL_OPTIONS` com `-XX:MaxRAMPercentage=70` para coexistência com os outros serviços no Docker Desktop.

### `Dockerfile.danfse`

- Baseado no Dockerfile oficial, com `ARG TARGETOS/TARGETARCH`, `-trimpath -ldflags="-s -w"`, usuário não-root, `HEALTHCHECK` e `wget` no runtime Alpine.
- Mantém `swag init` (validado); se quiser build 100% offline, basta remover as duas linhas do `go install`/`swag` — os arquivos em `api/swagger/` já estão versionados.

## 2.5 Compose

Ver [`compose/docker-compose.yml`](../compose/docker-compose.yml). Pontos de atenção:

- `depends_on` com `condition: service_healthy` garante que o MCP só aceite requisições quando os três backends estiverem prontos.
- `restart: unless-stopped`.
- `mem_limit` sugerido de 1,2 GB por API Java (cache Caffeine é volumoso); ajustar conforme a memória alocada no Docker Desktop.
- `VERSAO_OFFLINE_URL` / `VERSAO_URL`: as APIs tentam consultar `piloto-cbs.tributos.gov.br` no startup (3 tentativas, backoff de 2 s). Com internet isso é inofensivo; em rede fechada, aponte para um endpoint interno ou aceite o atraso de alguns segundos. A falha **não impede** o startup.

## 2.6 Riscos e mitigação

| Risco | Mitigação |
|---|---|
| Commit do Flyway muda e invalida o DB | SHA pinada em `fetch-upstream.sh`; reconstruir `rtc-db:local` explicitamente |
| `mvnw` baixa Maven na primeira build | cache mount do `~/.m2`; primeira build precisa de internet |
| JDK 25 inexistente no host | irrelevante — está dentro da imagem |
| Portas 8080 conflitantes | publicação `18xxx:porta-interna` |
| Apple Silicon | manifests arm64 confirmados; DANFSe corrigido com `TARGETARCH` |
| Startup lento por checagem de versão | tolerância já implementada; opcionalmente apontar para mock local |
| Payload > 500 KB rejeitado pelo regime-general | validar no MCP antes de enviar; dividir operações grandes |

## 2.6.1 Validação executada (Fase 1)

Comandos executados com sucesso neste ambiente:

```bash
./scripts/fetch-upstream.sh
docker build -f docker/Dockerfile.rtc-db -t rtc-db:local .
docker compose -f compose/docker-compose.yml up -d --build
./scripts/smoke-tests.sh
```

Resultados observados:

- Flyway aplicou **74 migrações** até `V0074`, com `integrity_check = ok` e FK válidas; DB final de **5,5 MB**.
- `mvnw` precisou de `curl` no estágio de build (o wrapper 3.2.0 baixa o JAR do Maven porque ele não está versionado) — os Dockerfiles já instalam `curl`.
- As 4 imagens foram construídas e os 4 containers ficaram `healthy` (regime e simples em ~27 s).
- Golden tests: regime geral `vCBS=1.80`; Simples Nacional `vCBSSN=222.00` / `vIBSSN=3.00` / `totalItem=225.00`; DANFSe `%PDF-1.7`, 1 página, 78.143 bytes.
- Headers do regime: `X-CALC-APP-VERSION: 1.7.3`, `X-CALC-DB-VERSION: V0074`.

## 2.7 O que **não** fazer

- Não montar o DB como volume gravável: a app abre `mode=ro` e o SQLite pode criar `-wal`/`-shm`.
- Não usar `openjdk:17/21`: Spring Boot 4 exige Java 25.
- Não rodar `java -jar` fora da raiz do projeto: o caminho do SQLite é relativo (dentro do container isso é resolvido com `WORKDIR /app`).
- Não confundir `canhoto` com `canho` no DANFSe (o parâmetro é `canhoto`).
