# Servidor MCP `rtc`

Adaptador fino (FastMCP) para as calculadoras oficiais da Receita Federal do Brasil. Ele **não implementa regras tributárias**: traduz chamadas MCP em chamadas HTTP para os containers `rtc-regime`, `rtc-simples` e `rtc-danfse`.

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

> [!IMPORTANT]
> O endpoint HTTP não tem autenticação. Use somente em `localhost` ou atrás de um reverse proxy HTTPS com autenticação e rate limit. Nunca exponha a porta `18000` diretamente na internet.

## Variáveis de ambiente

| Variável | Default | Uso |
|---|---|---|
| `MCP_TRANSPORT` | `stdio` | `stdio` ou `streamable-http` |
| `HOST` / `PORT` | `0.0.0.0` / `8000` | bind do modo HTTP (parâmetros do construtor no SDK ≥ 1.30) |
| `RTC_REGIME_URL` | `http://rtc-regime:8080` | API do regime geral |
| `RTC_REGIME_METRICS_URL` | `http://rtc-regime:9101` | health do regime geral |
| `RTC_SIMPLES_URL` | `http://rtc-simples:8082` | API do Simples Nacional |
| `RTC_DANFSE_URL` | `http://rtc-danfse:8080` | gerador de DANFSe |
| `RTC_OUTPUT_DIR` | `/output` | diretório onde os PDFs são gravados |

## Tools disponíveis

| Tool | O que faz | Argumentos principais | Retorno |
|---|---|---|---|
| `calcular_rtc_regime_geral_com_observabilidade` | Calcula CBS/IBS com rastro de execução das regras (recomendado para auditoria) | `cnpj`, `data_inicio_atividade`, `nfse` com `itensServico` (ver `docs/03-abordagem-mcp.md`) | JSON com `resultado` (valores monetários como string), `sha256_entrada`, `headers` com versões da app e do DB e `eventos` |
| `calcular_rtc_regime_geral` | Cálculo direto no endpoint de produção (`/api/v1/reforma-tributaria/calcular`) | Mesmos campos da tool acima | JSON oficial com `vBC`, `vCBS`, `vIBS` etc. |
| `calcular_simples_nacional` | Calcula CBS/IBS para uma atividade do Simples Nacional | `cnpj`, `codigo_atividade` (7 dígitos), `data_inicio_atividade`, `receita_bruta_anual`, `stc` (`0`/`1`/`2`) | JSON oficial com `vCBSSN`, `vIBSSN`, `totalItem`, `aliquota` |
| `listar_atividades_simples_nacional` | Lista atividades e alíquotas vigentes do Anexo III | `termo` (opcional, filtra por descrição ou código) | Array de atividades com código, descrição e alíquotas |
| `gerar_danfse` | Gera um DANFSe a partir de XML de NFS-e já assinado | `xml` (até 5 MiB), `nome_arquivo` (opcional) | `caminho` (no container), `bytes`, `sha256`, `base64` (somente se `incluir_base64=true`) |
| `consultar_erro_rtc` | Explica mensagens de erro/alerta do RTC em linguagem simples | `codigo` | Código, severidade, mensagem e causa provável |
| `status_rtc` | Checa saúde das três APIs acima e do output do PDF | — | JSON com `healthy`, `apis` e detalhes |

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
from mcp.client.streamable_http import streamablehttp_client
from mcp.client.session import ClientSession

async with streamablehttp_client("http://rtc-mcp:8000/mcp") as (r, w, _):
    async with ClientSession(r, w) as session:
        await session.initialize()
        print([t.name for t in (await session.list_tools()).tools])
```

## Segurança

- Nenhum argumento/resultado de tool é logado: XML e PDFs contêm dados fiscais.
- `gerar_danfse` sanitiza `nome_arquivo` (`basename` + whitelist) e grava somente em `RTC_OUTPUT_DIR`.
- Tamanhos são validados antes do transporte: 500 KB para JSON, 5 MiB para XML.
- `stc` é validado contra `{0,1,2}`.
