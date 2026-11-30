# Servidor MCP `rtc`

Adaptador fino (`MCPServer` do SDK Python v2) para as calculadoras oficiais da Receita Federal do Brasil. Ele **não implementa regras tributárias**: traduz chamadas MCP em chamadas HTTP para os containers `rtc-regime`, `rtc-simples` e `rtc-danfse`.

Implementa a revisão [2026-07-28](https://modelcontextprotocol.io/docs/2026-07-28/getting-started/intro) do protocolo: `server/discover` no lugar de `initialize`, `_meta` com identidade do servidor, listas cacheáveis e respostas sem sessão no caminho moderno. O mesmo endpoint também atende clientes `2025-11-25`.

> [!NOTE]
> Tudo roda em Docker. Você não precisa de Java, Go, Python, Maven ou Node.js instalados no seu computador — em macOS, Linux ou Windows.

## Antes de começar

Siga o [quick start](../README.md#quick-start) para subir os quatro serviços. O servidor MCP usa as URLs internas da rede `calculadora-rtc_default` (`http://rtc-regime:8080`, `http://rtc-simples:8082` e `http://rtc-danfse:8080`), então funciona da mesma forma com stdio ou HTTP.

```bash
docker compose -f compose/docker-compose.yml ps
curl -fsS http://localhost:18000/health   # {"status":"ok", ...}
```

## Escolhendo o transporte

| Transporte | Quando usar | Como o cliente inicia | Onde o servidor roda |
|---|---|---|---|
| **stdio** | Claude Desktop, Claude Code, Cursor e outros clientes locais | O cliente faz `docker run ... -i rtc-mcp:local` e conversa pela entrada/saída padrão |Um container efêmero por cliente, conectado à rede do Compose |
| **streamable-http** | ChatGPT, Gemini, clientes remotos, integrações e testes | O cliente aponta para `http://localhost:18000/mcp` | Serviço `rtc-mcp` já incluído no `docker compose up` |

Os dois modos expõem **exatamente as mesmas tools e recursos**. A diferença é apenas o canal de transporte.

### Protocolo e versões

| Item | Comportamento |
|---|---|
| Revisão negociada | `2026-07-28` via `server/discover` (sem `initialize` no caminho moderno) |
| Identidade | Cada resultado traz `io.modelcontextprotocol/serverInfo` no `_meta`; `tools/list`, `resources/list` e `server/discover` trazem `ttlMs`/`cacheScope` |
| Headers HTTP | Requests Streamable HTTP usam `Mcp-Method` e `Mcp-Name`; o SDK v2 cuida disso |
| Clientes antigos | `2025-11-25` continua funcionando: o mesmo app faz handshake/sessão quando o cliente pede |
| Estado | `stateless_http=True`: as tools não chamam o cliente, então não há sessão nem canal de retorno a manter |

`bash scripts/mcp-tests.sh` valida explicitamente `client.protocol_version`, a resposta de `server/discover`, os 7 tools, os 4 resources, uma chamada moderna, uma chamada legada e o stdio.

> [!IMPORTANT]
> O endpoint HTTP não tem autenticação. Use somente em `localhost` ou atrás de um reverse proxy HTTPS com autenticação e rate limit. Nunca exponha a porta `18000` diretamente na internet.

## Variáveis de ambiente

| Variável | Default | Uso |
|---|---|---|
| `MCP_TRANSPORT` | `stdio` | `stdio` ou `streamable-http` |
| `HOST` / `PORT` | `0.0.0.0` / `8000` | bind do modo HTTP (passados em `mcp.run(...)`, não no construtor, no SDK v2) |
| `RTC_REGIME_URL` | `http://rtc-regime:8080` | API do regime geral |
| `RTC_REGIME_METRICS_URL` | `http://rtc-regime:9101` | health do regime geral |
| `RTC_SIMPLES_URL` | `http://rtc-simples:8082` | API do Simples Nacional |
| `RTC_DANFSE_URL` | `http://rtc-danfse:8080` | gerador de DANFSe |
| `RTC_OUTPUT_DIR` | `/output` | diretório onde os PDFs são gravados |

## Tools disponíveis

| Tool | O que faz | Argumentos principais | Retorno |
|---|---|---|---|
| `calcular_rtc_regime_geral_com_observabilidade` | Calcula CBS/IBS com rastro de execução das regras (recomendado para auditoria) | `operacao` com `id`, `versao`, `dhFatoGerador`, `municipio` e `itens[]` (ver `docs/03-abordagem-mcp.md`) | JSON com `resultado` (valores monetários como string), `metadados` (versões da app/DB) e `aviso` quando os dados são simulados |
| `calcular_rtc_regime_geral` | Cálculo estrito (validação total; qualquer erro aborta o lote) | Mesmo `operacao` da tool acima | JSON oficial com `vBC`, `vCBS`, `vIBS` etc. |
| `calcular_simples_nacional` | Calcula CBS/IBS/ISSQN do Simples Nacional **não assistido** | `operacao` com `data`, `tpDoc`, regime, `aliquotasEfetivas` e `itens[]` | JSON com `resolucaoAliquotas`, `estadoItem`, totais e valores como string |
| `listar_atividades_simples_nacional` | Descobre códigos `cAtivSN` vigentes em uma data | `data` (`YYYY-MM-DD`) | Array de atividades com código e descrição |
| `gerar_danfse` | Gera um DANFSe (PDF A4) a partir de XML de NFS-e | `xml` (até 5 MiB), `stc` (`0`/`1`/`2`), `canhoto`, `nome_arquivo`, `incluir_base64` | `arquivo` (no container), `size_bytes`, `sha256`; `pdf_base64` só com `incluir_base64=true` |
| `consultar_erro_rtc` | Traduz `REG-NNN`/`VSN-NNN` para título e detalhe | `codigo`, `origem` (`regime_geral` ou `simples_nacional`) | Código, título, detalhe e erros estruturados |
| `status_rtc` | Checa saúde e versão das três APIs | — | JSON por serviço com status HTTP e corpo/versão |

Exemplos completos de payload, esquemas de `nfse` e o contrato de retorno de cada tool estão em [`docs/03-abordagem-mcp.md`](../docs/03-abordagem-mcp.md).

### Recursos MCP

Além das tools, o servidor publica recursos de exemplo para o agente usar como referência: `rtc://regime-geral/exemplo`, `rtc://simples-nacional/exemplo`, `rtc://danfse/exemplo-xml` e `rtc://notas-importantes`.

> [!TIP]
> Para confirmar a lista de tools em um cliente MCP, use `tools/list`. Pelo HTTP também dá para checar com o script do projeto: `bash scripts/mcp-tests.sh` (testa stdio e HTTP).

## stdio (Claude Desktop / Claude Code)

O Compose cria a rede `calculadora-rtc_default`. Configuração para `claude_desktop_config.json`:

**macOS / Linux** — o arquivo fica em `~/Library/Application Support/Claude/claude_desktop_config.json` (macOS) ou `~/.config/Claude/claude_desktop_config.json` (Linux). Substitua `/CAMINHO/ABSOLUTO/calculadora-rtc` pelo caminho real do clone:

```json
{
  "mcpServers": {
    "rtc": {
      "command": "docker",
      "args": [
        "run", "--rm", "-i",
        "--network", "calculadora-rtc_default",
        "-e", "MCP_TRANSPORT=stdio",
        "-e", "RTC_REGIME_URL=http://rtc-regime:8080",
        "-e", "RTC_REGIME_METRICS_URL=http://rtc-regime:9101",
        "-e", "RTC_SIMPLES_URL=http://rtc-simples:8082",
        "-e", "RTC_DANFSE_URL=http://rtc-danfse:8080",
        "-v", "/CAMINHO/ABSOLUTO/calculadora-rtc/output:/output",
        "rtc-mcp:local"
      ]
    }
  }
}
```

**Windows (PowerShell)** — o arquivo fica em `%APPDATA%\Claude\claude_desktop_config.json`. Use barras normais no bind mount e aspas escapadas no JSON; crie o diretório `output` antes:

```json
{
  "mcpServers": {
    "rtc": {
      "command": "docker",
      "args": [
        "run", "--rm", "-i",
        "--network", "calculadora-rtc_default",
        "-e", "MCP_TRANSPORT=stdio",
        "-e", "RTC_REGIME_URL=http://rtc-regime:8080",
        "-e", "RTC_REGIME_METRICS_URL=http://rtc-regime:9101",
        "-e", "RTC_SIMPLES_URL=http://rtc-simples:8082",
        "-e", "RTC_DANFSE_URL=http://rtc-danfse:8080",
        "-v", "C:/caminho/calculadora-rtc/output:/output",
        "rtc-mcp:local"
      ]
    }
  }
}
```

> [!IMPORTANT]
> No stdio, use **caminhos absolutos** no `-v`. `$PWD` funciona no macOS/Linux, mas não é expandido pelo Claude Desktop no Windows. Crie o diretório `output` antes (`mkdir -p output` ou `New-Item -ItemType Directory output`). Reinicie o cliente após editar a config.

## streamable HTTP (ChatGPT / Gemini / remoto)

O Compose já publica `http://localhost:18000/mcp` com `MCP_TRANSPORT=streamable-http` e `GET /health`.

Exemplo de cliente (dentro da rede do Compose, ou trocando o host para `localhost:18000` se estiver na máquina host):

```python
import anyio
from mcp import Client

async def main():
    async with Client("http://rtc-mcp:8000/mcp") as client:
        print(client.protocol_version)  # 2026-07-28
        print([t.name for t in (await client.list_tools()).tools])

anyio.run(main)
```

Para forçar a negociação antiga (teste de compatibilidade), use `Client(url, mode="legacy")`.

## Segurança

- Nenhum argumento/resultado de tool é logado: XML e PDFs contêm dados fiscais.
- `gerar_danfse` sanitiza `nome_arquivo` (`basename` + whitelist) e grava somente em `RTC_OUTPUT_DIR`.
- Tamanhos são validados antes do transporte: 500 KB para JSON, 5 MiB para XML.
- `stc` é validado contra `{0,1,2}`.
