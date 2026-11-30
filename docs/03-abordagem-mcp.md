# 3. Abordagem 2 — MCP para agentes de IA

## 3.1 Decisão de arquitetura

**Um único servidor MCP, adaptativo fino, proxyando HTTP para os três containers.** Não reimplementar regras tributárias dentro do MCP.

Motivos:

- As regras mudam com vigência (Flyway + versão do DB); qualquer cópia da lógica no MCP ficaria obsoleta.
- Os repos oficiais já expõem contratos HTTP estáveis e testes golden.
- Os valores monetários são `BigDecimal` serializados como **string**; o proxy repassa o JSON sem conversão.
- Um único servidor dá ao agente um vocabulário coerente (`calcular_*`, `consultar_*`, `gerar_*`) e um único ponto de configuração de rede/segurança.

Alternativas consideradas:

| Alternativa | Prós | Contras | Veredito |
|---|---|---|---|
| Proxy HTTP (escolhida) | Simples, desacoplado, funciona com qualquer linguagem | Mais um hop de rede | **Recomendada** |
| Bridge Go in-process no DANFSe | Sem HTTP, chama `ServicoGeracaoPdf.Executar` | Exige Go 1.27 no build do MCP e SDK Go; só cobre 1 de 3 serviços | Futuro |
| WASM (`danfseWasm.gerarPdf`) | Já retorna base64, roda no browser/Node | Não cobre as calculadoras Java; 5 MiB fixos | Futuro/embed |

## 3.2 Stack sugerida

Python 3.14 + [`mcp` SDK v2](https://py.sdk.modelcontextprotocol.io/) (`MCPServer`, `mcp==2.3.0`) + `httpx` + `pydantic`.

- `MCPServer` (novo nome de `FastMCP`) gera os JSON Schemas das tools a partir dos modelos Pydantic e suporta **stdio** e **streamable HTTP** no mesmo código.
- O SDK v2 implementa a revisão [2026-07-28](https://modelcontextprotocol.io/docs/2026-07-28/getting-started/intro): `server/discover`, `_meta` por request, `resultType`, `ttlMs`/`cacheScope`, `Mcp-Method`/`Mcp-Name` e nenhuma sessão no caminho moderno. Clientes `2025-11-25` continuam atendidos pelo mesmo app.
- `httpx` assíncrono com timeout configurável (cálculo e PDF podem ser lentos). O SDK v2 usa `httpx2` internamente; o `httpx` segue explícito porque é usado pelo adaptador para chamar as APIs RTC.
- TypeScript/@modelcontextprotocol/sdk é uma alternativa válida se o ecossistema do time for Node (Node 24 disponível); a lógica seria a mesma.

## 3.3 Catálogo de tools

| Tool | Serviço de origem | Finalidade | Observação |
|---|---|---|---|
| `calcular_rtc_regime_geral_com_observabilidade` | regime-regular `POST /api/calculadora/observabilidade/regime-geral` | **Tool principal** para regime geral | HTTP 200 com erro por item; não derruba o lote |
| `calcular_rtc_regime_geral` | regime-regular `POST /api/calculadora/regime-geral` | Cálculo estrito, quando o chamador quer validação total | 400/422 abortam tudo |
| `calcular_simples_nacional` | simples-nacional `POST /api/calculadora/observabilidade/simples-nacional/nao-assistido` | Cálculo do Simples Nacional com alíquotas informadas | Não expor a variante "assistida" (obsoleta) |
| `listar_atividades_simples_nacional` | simples-nacional `GET /api/calculadora/simples-nacional/atividades?data=` | Descobrir `cAtivSN` válido para uma data | Evita que o agente adivinhe códigos |
| `gerar_danfse` | danfse `POST /api/danfse?stc=&canhoto=` | Gerar PDF a partir de XML NFS-e | Salva em `/output` por padrão; base64 **opcional** |
| `consultar_erro_rtc` | catálogos `REG-*` e `VSN-*` | Traduzir códigos de erro para título | `origem: "regime_geral" | "simples_nacional"` |
| `status_rtc` | health/versão dos três | Saber se serviços estão prontos e qual versão do DB está ativa | Útil no início de uma conversa |

### Esquemas (resumo)

**`calcular_rtc_regime_geral_com_observabilidade`**

```jsonc
{
  "id": "string (obrigatório)",
  "versao": "string (obrigatório)",
  "dhFatoGerador": "string ISO-8601 com offset (obrigatório)",
  "municipio": 4314902,
  "uf": "RS (opcional, inferida do município)",
  "tpDoc": 55,
  "gCompraGov": { "tpEnteGov": 1, "tpOperGov": 1 },
  "itens": [{
    "numero": 1,
    "ncm": "24021000",
    "cst": "000",
    "cClassTrib": "000001",
    "baseCalculo": "200.00",
    "quantidade": "1",
    "unidade": "VN",
    "aliquotasNominais": { "cbs": "8.4", "ibsEstadual": "0.05", "ibsMunicipal": "0.05" }
  }]
}
```

Campos não modelados explicitamente no esqueleto (`gComponentesBC`, `impostoSeletivo`, `tributacaoRegular`) são aceitos via `extra="allow"` e repassados integralmente — ver doc §1.2 para a lista completa.

**`calcular_simples_nacional`**

```jsonc
{
  "id": "op-1", "versao": "3.0.0", "data": "2027-03-15",
  "tpDoc": "91",
  "opSimpNac": "3", "regApIBSCBSSN": "1", "regApTribSN": "1",
  "aliquotasEfetivas": {
    "fatorR": true,
    "anexoIII": { "pCBSSN": "2.2154", "pIBSSN": "0.0257",
                  "semRedistribuicaoISS": { "pCBSSN": "1.99", "pIBSSN": "0.0231" } }
  },
  "itens": [{ "numero": 1, "cAtivSN": "07", "cClassTrib": "000001",
              "baseCalculo": "10000.00", "tribISSQN": "1", "tpRetISSQN": "1" }]
}
```

**`gerar_danfse`**

```jsonc
{
  "xml": "<NFSe ...>...</NFSe>",   // obrigatório, <= 5 MiB
  "stc": 0,                         // 0=válida, 1=substituída, 2=cancelada
  "canhoto": true,
  "incluir_base64": false,          // true só quando o agente precisa do binário inline
  "nome_arquivo": "danfse.pdf"      // sanitizado; gravado somente em /output
}
```

Retorno padrão:

```json
{
  "arquivo": "/output/danfse.pdf",
  "size_bytes": 78143,
  "sha256": "...",
  "content_type": "application/pdf",
  "observacao": "PDF salvo no volume compartilhado; use incluir_base64=true para o binário."
}
```

Com `incluir_base64=true`, o retorno também traz `pdf_base64`. No Windows, o mesmo PDF está em `.\output\danfse.pdf` (o `arquivo` retornado é o caminho dentro do container).

## 3.4 Regras de tradução que o adaptador deve respeitar

1. **Nunca converter dinheiro para `number`.** Repassar strings (`"222.00"`).
2. **Preservar metadados:** `X-CALC-APP-VERSION`, `X-CALC-DB-VERSION` e `x-warning-dados-simulados` entram no texto de resposta da tool. Aviso `6` (dados simulados) deve ser explícito para o agente.
3. **Erros estruturados:** `ProblemDetail` (`type/title/detail/errors[]`) e `ErroDetalhe` (`code/pointer/detail`) viram mensagem de erro legível, mantendo `code` e `pointer`. Nunca achatar para "erro 422".
4. **Erro por item não é erro da tool:** no endpoint de observabilidade, `estadoItem != CALCULADO` continua sendo `content` normal; o agente decide como reagir.
5. **Limites antes do transporte:** 500 KB para JSON (limite da API) e 5 MiB para XML (limite do DANFSe). Rejeitar localmente com mensagem clara.
6. **Timeout:** 10 s para health, 60 s para cálculo e 120 s para geração de PDF (o serviço não define `WriteTimeout`). Sem retry automático em POST — operações não são idempotentes do ponto de vista do chamador.
7. **Privacidade:** não logar argumentos nem resultados das tools. XML contém CNPJ/CPF; PDF contém dados fiscais. O serviço Go já redonda; o MCP não pode registrar em log.
8. **Caminhos:** `nome_arquivo` é sanitizado (`basename` + whitelist); escrita restrita a `RTC_OUTPUT_DIR`.

## 3.5 Transportes e compatibilidade com agentes

| Agente | Transporte | Como configura |
|---|---|---|
| Claude Desktop / Claude Code | **stdio** (local) | entrada `mcpServers.rtc.command = "docker run -i ..."` |
| ChatGPT / Gemini (web) | **streamable HTTP** (remoto) | URL HTTPS pública + autenticação |
| Cursor / Windsurf / VS Code | stdio ou HTTP | mesmo servidor, variável `MCP_TRANSPORT` |

O servidor lê `MCP_TRANSPORT` (`stdio` | `streamable-http`). No SDK v2, `host`/`port` vão em `mcp.run(...)` e `custom_route` registra `GET /health` no modo HTTP; o healthcheck do Compose consulta essa URL. As tools não fazem callbacks para o cliente, então `stateless_http=True` é seguro e evita sessões também para clientes antigos.

> **Importante:** MCP remoto exige HTTPS e autenticação. Não publicar `:18000` diretamente na internet; colocar atrás de reverse proxy com token/OAuth e allowlist. A versão stdio roda apenas no Docker Desktop e não abre portas.

Exemplo para Claude Desktop (macOS), com a rede do Compose:

```json
{
  "mcpServers": {
    "rtc": {
      "command": "docker",
      "args": ["run", "--rm", "-i",
               "--network", "calculadora-rtc_default",
               "-e", "MCP_TRANSPORT=stdio",
               "-e", "RTC_REGIME_URL=http://rtc-regime:8080",
               "-e", "RTC_SIMPLES_URL=http://rtc-simples:8082",
               "-e", "RTC_DANFSE_URL=http://rtc-danfse:8080",
               "-v", "$PWD/output:/output",
               "rtc-mcp:local"]
    }
  }
}
```

O nome da rede assume o projeto `calculadora-rtc` (definido em `name:` no Compose). No Windows, use `C:/caminho/calculadora-rtc/output:/output` no lugar de `$PWD/output` (caminho absoluto, barras normais) — ver [`mcp/README.md`](../mcp/README.md) para os três exemplos completos de configuração.

## 3.6 Recursos e prompts além das tools

Para reduzir erro de preenchimento pelo agente, o servidor pode expor:

- **Resources:** `rtc://regime-geral/exemplo`, `rtc://simples-nacional/exemplo`, `rtc://danfse/exemplo-xml`, `rtc://erros/reg`, `rtc://erros/vsn`.
- **Prompt** `rtc:preparar-operacao`: instruções para escolher `dhFatoGerador`, `cst`/`cClassTrib`, `ncm`, alíquotas efetivas e para interpretar `estadoItem`/`x-warning-dados-simulados`.

Isso é especialmente útil porque o agente precisa saber que:
- `cst` = 3 dígitos e `cClassTrib` = 6 dígitos (como **string**);
- `ncm` e `nbs` são mutuamente exclusivos;
- datas após 2025 produzem cálculo simulado;
- o Simples Nacional "não assistido" exige alíquotas efetivas fornecidas pelo chamador.

## 3.7 Testes de conformidade do MCP

Usar os casos golden dos repos como fixtures:

| Caso | Origem | Expectativa via MCP |
|---|---|---|
| `ncm=24021000`, base 200, 2026-01-01 | `Teste_000001_1` | `vBC="200.00"`, `vCBS="1.80"`, aviso de simulado |
| `cenario_01_uniao`, 2027-01-01 | compras governamentais | `calculoSimulado=true`, `vCBS="17.00"` |
| NFS-e `cAtivSN=07`, base 10000, 2027-03-15 | simples-nacional | `vCBSSN="222.00"`, `vIBSSN="3.00"`, `totalItem="225.00"` |
| `stc=abc` no DANFSe | controller test | erro MCP com `parâmetro stc inválido: deve ser 0, 1 ou 2` |
| XML mínimo `NFS123` | preparation test | arquivo PDF com `%PDF-` e ~78 KB |

Automatizar com `pytest` + `httpx.MockTransport` (sem depender dos containers) e um segundo conjunto `docker compose run --rm mcp-tests` apontando para os serviços reais.

## 3.8 Esqueleto implementado

[`mcp/server.py`](../mcp/server.py) contém as tools, os modelos Pydantic, o cliente HTTP, o helper de PDF e os resources.

### Validação executada (MCP SDK v2 / spec 2026-07-28)

- `streamable-http`: `Client(url)` negociou `protocol_version=2026-07-28` via `server/discover`; a descoberta trouxe `supported_versions`, `ttlMs`, `cacheScope`, `resultType="complete"` e `io.modelcontextprotocol/serverInfo` com nome `rtc`.
- Foram listadas as **7 tools** e os **4 resources**; `calcular_rtc_regime_geral_com_observabilidade` devolveu `vBC="200.00"` / `vCBS="1.80"`, metadados `X-CALC-APP-VERSION: 1.7.3` / `X-CALC-DB-VERSION: V0074` e `_meta` do servidor na resposta.
- `gerar_danfse`: gravou `/output/danfse.pdf` (78.143 bytes, SHA-256 de 64 caracteres), sem base64 no retorno.
- Cliente legado `Client(url, mode="legacy")` negociou `2025-11-25`, listou as tools e chamou `status_rtc` com sucesso no mesmo endpoint.
- `stdio`: o cliente spawnou o processo, também negociou `2026-07-28` e listou tools/resources.

**Diferença v1 → v2 aplicada:** `FastMCP` virou `MCPServer`; `host`/`port` saíram do construtor e agora vão em `mcp.run(transport="streamable-http", host=..., port=..., stateless_http=True)`; `custom_route("/health")` continua válido. As tools, os modelos Pydantic e o cliente `httpx` das APIs RTC não mudaram.

Ainda pendente para produção: fixtures automatizados de golden test e hardening de autenticação/rate limit no modo HTTP.
