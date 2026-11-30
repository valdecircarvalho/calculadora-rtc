# 1. Análise dos repositórios

Base: clones locais em `/tmp/opencode/repo-{regular,simples,danfse}`, feitos em 29/11/2026. Nenhum arquivo dos repos oficiais foi alterado.

## 1.1 Quadro comparativo

| | regime-regular | simples-nacional | gerador-danfse |
|---|---|---|---|
| Commit observado | `0d4b073` (tag `1.7.3` + 1 commit) | `a926d5a` | `8d79e6b` (header `1.0.0`) |
| Linguagem / build | Java 25, Maven Wrapper 3.9.5 | Java 25, Maven Wrapper 3.9.5 | Go 1.27, `go.mod` (sem `vendor/`) |
| Framework | Spring Boot 4.1.2 | Spring Boot 4.1.2 | Echo v5 + Folio (PDF direto) |
| Artefato | `target/api-regime-geral.jar` | `target/api-simples-nacional.jar` | binário estático `danfse-service` (+ alvo WASM) |
| Porta / context | `8080/api`, actuator `9101` | `8082/api`, actuator `9103` | `8080`, `/health/live`, `/health/ready` |
| Banco | SQLite `calculadora-pro.db`, **gerado no build**, aberto `mode=ro` | **Mesmo DB**, mas o SQL vem do repo `regime-regular` | Nenhum; catálogo de 5.553 localidades embutido |
| Perfil obrigatório | `offline` | `offline` | nenhum |
| Dependência externa no startup | checagem de versão em `piloto-cbs.tributos.gov.br` (falha tolerada, 3 tentativas) | idem (`VERSAO_URL`) | OTLP opcional (desligado por padrão) |
| Dockerfile no repo | não | não | **sim** (multi-stage, mas com `GOARCH=amd64` fixo) |
| CLI própria | não | não | não (HTTP server + WASM) |

**Consequência direta para o Mac:** depois da dockerização não é necessário instalar JDK 25, Maven, Go, Task ou qualquer biblioteca de PDF. Basta Docker Desktop. As imagens `eclipse-temurin:25-jdk/jre` e `golang:1.27.1` possuem manifests `linux/arm64` confirmados, então não é preciso emular amd64 (exceto se o Dockerfile do DANFSe for usado sem a correção multi-arch).

---

## 1.2 `calculadora-rtc-regime-regular`

### Como executar (fora do Docker)

```bash
mkdir -p ./calculadora/db
./mvnw flyway:migrate -Dflyway.configFiles=./flyway/flyway-pro.conf --batch-mode --errors
./mvnw clean test jacoco:report
./mvnw clean package
java -Dspring.profiles.active=offline -jar target/api-regime-geral.jar   # a partir da raiz do repo
```

O `java -jar` precisa ser executado na raiz porque o caminho do SQLite é relativo (`./calculadora/db/calculadora-pro.db`).

### Banco

`flyway/flyway-pro.conf` aponta para `jdbc:sqlite:file:./calculadora/db/calculadora-pro.db?...`; há 76 arquivos SQL (~5 MB) em `flyway/sql/{criacao,manutencao}` (`B0001` + `V0002`…`V0074`). Em runtime a URL é `mode=ro` — **não montar volume gravável nesse caminho**.

### Endpoints relevantes

| Endpoint | Uso | Observação |
|---|---|---|
| `POST /api/calculadora/regime-geral` | cálculo estrito | `@Valid`; qualquer erro aborta (400 validação / 422 negócio) |
| `POST /api/calculadora/observabilidade/regime-geral` | **recomendado para MCP** | processa item a item com virtual threads; HTTP 200 com `estadoItem` e `erros` por item |
| `GET /api/calculadora/observabilidade/erros?codigo=REG-011` | catálogo de erros | útil como recurso MCP |
| `POST /base-calculo/base-calculo-unificada[-nfse]`, `POST /xml/generate?tipo=nfe`, `POST /xml/validate`, `GET /dados-abertos/...` | complementares | fora do escopo inicial do MCP |

### Contrato de entrada (`OperacaoInput`)

```json
{
  "id": "6194602ea71cbf9431c236de4409d920",
  "versao": "0.0.1",
  "dhFatoGerador": "2026-01-01T09:50:05-03:00",
  "municipio": 4314902,
  "uf": "RS",
  "tpDoc": 55,
  "gCompraGov": { "tpEnteGov": 1, "tpOperGov": 1 },
  "itens": [{
    "numero": 1,
    "ncm": "24021000",
    "cst": "000",
    "cClassTrib": "000001",
    "baseCalculo": 200,
    "quantidade": 1,
    "unidade": "VN"
  }]
}
```

- `dhFatoGerador` (ISO-8601 com offset) é o campo preferido; `dataHoraEmissao` é deprecado, mas ainda aceito como fallback.
- `uf` é opcional (inferida do município). `tpDoc` opcional (ex.: 55 NF-e, 65 NFC-e).
- Item aceita `ncm` **ou** `nbs`, `impostoSeletivo`, `tributacaoRegular`, `gComponentesBC` (vProd, vFrete, vSeg, vDesc, vPIS, …) e `aliquotasNominais`.
- `aliquotasNominais` é **obrigatório a partir de 01/01/2027 e proibido antes**; quando informado, o resultado é `calculoSimulado: true`.

### Contrato de saída

```json
{
  "oper": { "gCompraGov": { "tpEnteGov": 1, "pRedutor": "0.00" } },
  "objetos": [{
    "nObj": 1,
    "estadoItem": "CALCULO_SIMULADO",
    "tribCalc": {
      "IBSCBS": {
        "CST": "000", "cClassTrib": "000001",
        "gIBSCBS": {
          "vBC": "200.00",
          "gCBS": { "pCBS": "8.40", "vCBS": "17.00" },
          "gIBSUF": { "pIBSUF": "0.05", "vIBSUF": "0.10" },
          "gIBSMun": { "pIBSMun": "0.05", "vIBSMun": "0.10" }
        }
      }
    },
    "erros": []
  }],
  "total": { "tribCalc": { "IBSCBSTot": { "vBCIBSCBS": "200.00" } } }
}
```

Regras importantes de serialização:

- **Todos os valores monetários/alíquotas são strings** (`"200.00"`, `"8.40"`), nunca `number`. O adaptador MCP **não deve** converter para float.
- Estados possíveis: `CALCULADO`, `CALCULO_SIMULADO`, `INCONSISTENCIA_ENTRADA`, `NAO_IMPLEMENTADO`, `FALHA_TECNICA`.
- Totais somam apenas itens calculados/simulados.
- Erro por item: `{ "code": "REG-011", "title": "NCM não vinculada", "pointer": "#/itens/3/ncm", "detail": "...", "type": "http://.../erros?codigo=REG-011" }`.
- Headers de resposta a preservar: `X-CALC-APP-VERSION`, `X-CALC-DB-VERSION`, `x-warning-dados-simulados` (`1`…`6`). **Qualquer fato gerador após 2025-12-31 já dispara ao menos o aviso 6** — o agente precisa ser avisado de que os dados são simulados.
- Limite de payload HTTP: 500 KB. Erros usam RFC 9457 `ProblemDetail`.

Caso golden mínimo (teste `Teste_000001_1`): `ncm=24021000`, base `200`, data `2026-01-01` ⇒ `vBC=200.00`, `pCBS=0.90`, `vCBS=1.80`, `pIBSUF=0.10`, `vIBSUF=0.20`.

---

## 1.3 `calculadora-rtc-simples-nacional`

### Particularidade crítica

Este repo **não tem `flyway/`, nem `application.yml`, nem SQL**. O CI busca `flyway/` do repo `regime-regular`. Portanto, para rodar localmente é preciso:

```bash
mkdir -p calculadora/db
git clone --depth 1 --filter=blob:none --sparse \
  https://github.com/ReceitaFederal/calculadora-rtc-regime-regular.git /tmp/regular
git -C /tmp/regular sparse-checkout set flyway
cp -R /tmp/regular/flyway ./flyway
./mvnw flyway:migrate -Dflyway.configFiles=./flyway/flyway-pro.conf --batch-mode --errors
./mvnw clean package
java -Dspring.profiles.active=offline -jar target/api-simples-nacional.jar
```

> A proposta de imagem `rtc-db:local` (§2) resolve exatamente isso, uma vez para os dois serviços.

### Contrato de entrada (endpoint recomendado)

`POST /api/calculadora/observabilidade/simples-nacional/nao-assistido` — o chamador fornece as alíquotas efetivas. O endpoint "assistido" clássico está obsoleto e não deve ser exposto no MCP.

```json
{
  "id": "op-1",
  "versao": "3.0.0",
  "data": "2027-03-15",
  "tpDoc": "91",
  "opSimpNac": "3",
  "regApIBSCBSSN": "1",
  "regApTribSN": "1",
  "aliquotasEfetivas": {
    "fatorR": true,
    "anexoIII": {
      "pCBSSN": "2.2154",
      "pIBSSN": "0.0257",
      "semRedistribuicaoISS": { "pCBSSN": "1.99", "pIBSSN": "0.0231" }
    }
  },
  "itens": [{
    "numero": 1, "cAtivSN": "07", "cClassTrib": "000001",
    "baseCalculo": "10000.00", "valorImpostoSeletivo": "0.00",
    "tribISSQN": "1", "tpRetISSQN": "1"
  }]
}
```

- `tpDoc`: `55/65/57/67/63/93/62` (CRT, usa `CRT` + `tpRegimeIBSCBS`) ou `91` (NFS-e, usa `opSimpNac` + `regApIBSCBSSN` + `regApTribSN`). NFS-e aceita **exatamente 1 item** (`VSN-034`).
- Alíquotas efetivas: strings com até 34 casas decimais; obrigatórias salvo no regime `SOMENTE_RECEITA` (`VSN-039`).
- `fatorR` obrigatório quando a atividade é `09` (`VSN-040`).

### Contrato de saída

Top-level, nesta ordem: `oper`, `resolucaoAliquotas`, `objetos`, `total`.

```json
{
  "oper": {
    "data": "2027-03-15", "tpDoc": "91", "opSimpNac": "3",
    "regimeApuracao": "SN_PLENO"
  },
  "resolucaoAliquotas": {
    "fatorR": true, "indSublimite": false, "avisos": [],
    "itens": [{
      "numero": 1, "cAtivSN": "07", "anexoAplicado": "III",
      "tipoAliquota": "COM_REDISTRIBUICAO", "regraAliquota": "PADRAO",
      "pIBSSN": "0.0257", "pCBSSN": "2.2154"
    }]
  },
  "objetos": [{
    "nObj": 1, "estadoItem": "CALCULADO",
    "tribCalc": {
      "vBC": "10000.00", "pIBSSN": "0.03", "vIBSSN": "3.00",
      "pCBSSN": "2.22", "vCBSSN": "222.00", "totalItem": "225.00"
    }
  }],
  "total": {
    "vBC": "10000.00", "vIBSSNtot": "3.00", "vCBSSNtot": "222.00",
    "totalIs": "0.00", "totalTributos": "225.00"
  }
}
```

- `estadoItem`: `CALCULADO`, `NAO_CALCULADO`, `NAO_IMPLEMENTADO`, `INCONSISTENCIA_ENTRADA`, `FALHA_TECNICA`; `motivoEstado = {codigo, descricao}` quando aplicável.
- `regimeApuracao`: `SN_PLENO`, `SN_SUBLIMITE`, `PENDENTE`, `PENDENTE_SUBLIMITE`, `SOMENTE_RECEITA`. Em regime pendente, os valores aparecem em `vIBSPendSusp` / `vCBSPendSusp` e `totalItem = 0.00`.
- Arredondamento **HALF_EVEN**, uma única vez por valor publicado; totais somam os valores já publicados.
- Catálogo de erros: `VSN-000`…`VSN-051` + `VSN-999`; **`VSN-008`/`VSN-009` aposentados** (GET retorna 404).
- Auxiliares úteis para agentes: `GET /api/calculadora/simples-nacional/atividades?data=YYYY-MM-DD` e `GET /api/calculadora/observabilidade/simples-nacional/erros?codigo=VSN-001`.

> Atenção: `docs/exemplos.md` deste repo está **desatualizado** (copiado da API do regime geral). Não usar como fonte do contrato.

---

## 1.4 `calculadora-rtc-gerador-danfse`

### Não é Java

É um serviço Go (Echo v5) que converte **XML de NFS-e nacional** (raiz `<NFSe>`) em **PDF A4** usando `github.com/carlos7ags/folio` diretamente — sem navegador, sem HTML, sem XSD, sem banco, sem gateway. O catálogo de 5.526 municípios + 27 UFs está embutido no binário. Há também um alvo WASM (`danfseWasm.gerarPdf`) que já fala JSON.

### Contrato HTTP

```http
POST /api/danfse?stc=0&canhoto=true
Content-Type: application/xml

<NFSe versao="1.00"> ... </NFSe>
```

| Parâmetro | Default | Valores |
|---|---|---|
| corpo | obrigatório | XML bruto, UTF-8, raiz `NFSe`, `infNFSe/@Id` não vazio, máx. 5 MiB (teto 32 MiB via `XML_MAX_SIZE_BYTES`) |
| `stc` | `0` | `0` válida, `1` substituída, `2` cancelada (marca d'água) |
| `canhoto` | `true` | `true`/`false` (case-insensitive) |

Sucesso: `200`, `Content-Type: application/pdf`, `Content-Disposition: attachment; filename="danfse.pdf"`, `X-Request-Id` gerado pelo servidor. Erro: `200`-fora → `{"sucesso":false,"mensagem":"..."}` (ex.: `parâmetro stc inválido: deve ser 0, 1 ou 2`). Health: `/health/live`, `/health/ready`.

**Validação empírica:** realizei `docker build` + smoke test neste repo. Imagem ~80 MB; PDF gerado com 78.149 bytes, 1 página; `/health/*` OK; erro 400 confirmado. O Dockerfile original funciona, mas fixa `GOARCH=amd64`.

### Contrato WASM (referência de nomenclatura para o MCP)

Entrada: `{"xml":"<NFSe .../>","stc":0,"canhoto":true}` → saída: `{"pdf":"<base64>","size":12345}` ou `{"error":"..."}`.

### XML mínimo aceito (golden)

```xml
<NFSe versao="1.00">
  <infNFSe Id="NFS123" dhProc="2026-07-14T10:00:00-03:00">
    <nNFSe>1</nNFSe><ambGer>1</ambGer><cStat>100</cStat>
    <DPS><infDPS>
      <nDPS>1</nDPS><serie>1</serie>
      <dhEmi>2026-07-14T10:00:00-03:00</dhEmi>
      <dCompet>2026-07-14</dCompet>
      <tpEmit>1</tpEmit><tpAmb>1</tpAmb>
      <prest><regTrib><opSimpNac>1</opSimpNac></regTrib></prest>
      <serv><cServ><cTribNac>010101</cTribNac>
        <xDescServ>Servico de Teste Completo</xDescServ></cServ>
        <infoCompl><xInfComp>Informacao complementar</xInfComp></infoCompl>
      </serv>
      <valores>
        <vServPrest><vServ>100</vServ></vServPrest>
        <trib><tribMun><tribISSQN>1</tribISSQN></tribMun></trib>
      </valores>
    </infDPS></DPS>
    <emit><CNPJ>12345678000195</CNPJ><xNome>Prestador</xNome>
      <enderNac><cMun>3550308</cMun><CEP>01001000</CEP></enderNac></emit>
    <valores><vLiq>100</vLiq></valores>
  </infNFSe>
</NFSe>
```

Segurança já implementada no serviço: rejeita `DOCTYPE`/`ENTITY`, repara `&` solto, limita tamanho antes e depois da sanitização, **não loga XML/PDF/dados fiscais**, `X-Request-Id` sempre gerado no servidor (o inbound é descartado). O MCP deve seguir a mesma regra.

---

## 1.5 Síntese das armadilhas que o projeto precisa endereçar

1. **JDK 25 obrigatório** nas duas APIs Java (Spring Boot 4 / Jackson 3).
2. **DB compartilhado e versionado em outro repo** — precisa de pin de commit.
3. **SQLite em `mode=ro`** — não montar volume gravável; gerar na imagem.
4. **Valores monetários como string** — conversão para `number` no MCP causaria perda de precisão.
5. **Dados simulados** para fato gerador > 2025 — sinalizar ao agente via header/aviso.
6. **Endpoint estrito vs. observabilidade** — preferir o segundo para não derrubar a resposta por um item inválido.
7. **PDF em base64 estoura contexto** — salvar em arquivo por padrão.
8. **DANFSe com `GOARCH=amd64` fixo** — corrigir para multi-arch no Mac Apple Silicon.
9. **Falha de privacidade** se o adaptador MCP logar argumentos das tools (XML contém CNPJ/CPF).
