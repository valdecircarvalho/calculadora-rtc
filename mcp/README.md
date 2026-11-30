# Servidor MCP `rtc`

Adaptativo fino (FastMCP) para as calculadoras da Receita Federal.Não implementa regras tributárias: apenas traduz chamadas MCP em chamadas HTTP para os containers `rtc-regime`, `rtc-simples` e `rtc-danfse`.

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

## Tools

`calcular_rtc_regime_geral_com_observabilidade`, `calcular_rtc_regime_geral`, `calcular_simples_nacional`, `listar_atividades_simples_nacional`, `gerar_danfse`, `consultar_erro_rtc`, `status_rtc`.

Recursos: `rtc://regime-geral/exemplo`, `rtc://simples-nacional/exemplo`, `rtc://danfse/exemplo-xml`, `rtc://notas-importantes`.

## stdio (Claude Desktop / Claude Code)

O Compose cria a rede `calculadora-rtc_default`. Configuração para `claude_desktop_config.json` no macOS:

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
        "-v", "$PWD/output:/output",
        "rtc-mcp:local"
      ]
    }
  }
}
```

> Se os serviços estiverem rodando no Docker Desktop do Mac, `$PWD/output` deve ser o diretório `calculadora-rtc/output` (crie com `mkdir -p output`).

## streamable HTTP (ChatGPT / Gemini / remoto)

O Compose já publica `http://localhost:18000/mcp` com `MCP_TRANSPORT=streamable-http` e `GET /health`.

Exemplo de cliente (dentro da rede do Compose):

```python
from mcp.client.streamable_http import streamablehttp_client
from mcp.client.session import ClientSession

async with streamablehttp_client("http://rtc-mcp:8000/mcp") as (r, w, _):
    async with ClientSession(r, w) as session:
        await session.initialize()
        print([t.name for t in (await session.list_tools()).tools])
```

**Não exponha a porta 18000 diretamente na internet.** Para uso remoto, coloque atrás de reverse proxy HTTPS com autenticação (token/OAuth) e rate limit.

## Segurança

- Nenhum argumento/resultado de tool é logado: XML e PDFs contêm dados fiscais.
- `gerar_danfse` sanitiza `nome_arquivo` (`basename` + whitelist) e grava somente em `RTC_OUTPUT_DIR`.
- Tamanhos são validados antes do transporte: 500 KB para JSON, 5 MiB para XML.
- `stc` é validado contra `{0,1,2}`.
