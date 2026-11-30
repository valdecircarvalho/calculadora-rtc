"""Servidor MCP para as calculadoras RTC da Receita Federal.

Protocolo: MCP 2026-07-28 (SDK Python v2). O servidor responde a
`server/discover`, não usa `initialize`/sessões no caminho moderno e marca
cada resultado com `io.modelcontextprotocol/serverInfo` no `_meta`. Clientes
2025-11-25 continuam suportados pelo mesmo endpoint Streamable HTTP.

Transportes:
    MCP_TRANSPORT=stdio             -> Claude Desktop / Claude Code
    MCP_TRANSPORT=streamable-http   -> clientes remotos (atrás de proxy HTTPS)

Nada de Java/Go é necessário no host: este processo apenas faz proxy HTTP
para os containers rtc-regime, rtc-simples e rtc-danfse.

AVISO: não loga argumentos/resultados de tools (dados fiscais). Validar com
os golden tests antes de uso em produção.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

import httpx
from mcp.server import MCPServer
from pydantic import BaseModel, ConfigDict, Field
from starlette.requests import Request
from starlette.responses import JSONResponse

# No SDK v2 os parâmetros de transporte (host/port) mudam para `run()`;
# o construtor descreve apenas a identidade e o comportamento do servidor.
mcp = MCPServer(
    "rtc",
    instructions=(
        "Use as tools RTC para calcular CBS/IBS com as calculadoras oficiais. "
        "Preserve valores monetários como strings, repasse avisos de dados "
        "simulados e consulte os recursos rtc:// antes de preencher os payloads."
    ),
)

REGIME_URL = os.getenv("RTC_REGIME_URL", "http://rtc-regime:8080").rstrip("/")
SIMPLES_URL = os.getenv("RTC_SIMPLES_URL", "http://rtc-simples:8082").rstrip("/")
DANFSE_URL = os.getenv("RTC_DANFSE_URL", "http://rtc-danfse:8080").rstrip("/")
REGIME_METRICS_URL = os.getenv("RTC_REGIME_METRICS_URL", "http://rtc-regime:9101").rstrip("/")
OUTPUT_DIR = Path(os.getenv("RTC_OUTPUT_DIR", "/output"))

MAX_JSON_BYTES = 500_000          # limite da API do regime geral
MAX_XML_BYTES = 5 * 1024 * 1024   # limite padrão do gerador-danfse

META_HEADERS = (
    "X-CALC-APP-VERSION",
    "X-CALC-DB-VERSION",
    "x-warning-dados-simulados",
)


# --------------------------------------------------------------------------- #
# Modelos de entrada (campos extras são repassados integralmente à API)
# --------------------------------------------------------------------------- #
class PassThrough(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)


class ItemRegimeInput(PassThrough):
    numero: int = Field(..., ge=1, le=9_999_999)
    cst: str = Field(..., pattern=r"^\d{3}$", description="CST com 3 dígitos, como string")
    cClassTrib: str = Field(..., pattern=r"^\d{6}$", description="Classificação tributária com 6 dígitos")
    ncm: str | None = Field(default=None, description="NCM (mutuamente exclusivo com nbs)")
    nbs: str | None = Field(default=None, description="NBS (mutuamente exclusivo com ncm)")
    baseCalculo: str | float | int | None = Field(default=None, description="Decimal como string, ex.: '200.00'")
    quantidade: str | float | int | None = None
    unidade: str | None = None


class OperacaoRegimeInput(PassThrough):
    id: str = Field(..., description="Identificador da operação/ROC")
    versao: str = Field(..., description="Versão do payload, ex.: '0.0.1'")
    dhFatoGerador: str = Field(..., description="ISO-8601 com offset, ex.: '2026-01-01T09:50:05-03:00'")
    municipio: int = Field(..., ge=0, le=9_999_999, description="Código IBGE do município")
    uf: str | None = Field(default=None, max_length=2, description="Opcional; inferida do município se ausente")
    tpDoc: int | None = Field(default=None, ge=1, le=999, description="Ex.: 55 NF-e, 65 NFC-e")
    itens: list[ItemRegimeInput] = Field(..., min_length=1)


class ItemSimplesInput(PassThrough):
    numero: int = Field(..., ge=1)
    cAtivSN: str = Field(..., description="Código da atividade do Simples Nacional, ex.: '07'")
    cClassTrib: str = Field(..., pattern=r"^\d{6}$")
    baseCalculo: str | float | int
    valorImpostoSeletivo: str | float | int | None = None
    ncm: str | None = None
    nbs: str | None = None
    tribISSQN: str | None = None
    tpRetISSQN: str | None = None
    tpBM: str | None = None


class OperacaoSimplesInput(PassThrough):
    id: str
    versao: str
    data: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$", description="Data que governa todas as vigências")
    tpDoc: str = Field(..., description="'55'/'65'/... (CRT) ou '91' (NFS-e)")
    CRT: str | None = Field(default=None, description="Somente documentos CRT: '1'|'2'|'3'|'4'")
    tpRegimeIBSCBS: str | None = Field(default=None, description="Somente CRT: '1'|'2'")
    opSimpNac: str | None = Field(default=None, description="Somente NFS-e: '1'..'4'")
    regApIBSCBSSN: str | None = Field(default=None, description="Somente NFS-e: '1'|'2'|'3'")
    regApTribSN: str | None = Field(default=None, description="Somente NFS-e: '1'|'2'|'3'")
    tpEnteGov: str | None = Field(default=None, description="'1' União, '2' Estado, '3' DF, '4' Município")
    aliquotasEfetivas: dict[str, Any] | None = Field(
        default=None,
        description="Alíquotas efetivas por anexo; obrigatório salvo no regime SOMENTE_RECEITA",
    )
    itens: list[ItemSimplesInput] = Field(..., min_length=1)


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _dump(model: BaseModel) -> dict[str, Any]:
    """Exclui nulos para não conflitar com as validações das APIs oficiais."""
    return model.model_dump(mode="json", exclude_none=True)


def _check_size(payload: dict[str, Any]) -> None:
    size = len(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
    if size > MAX_JSON_BYTES:
        raise ValueError(
            f"Payload de {size} bytes excede o limite de {MAX_JSON_BYTES} bytes da API RTC. "
            "Divida a operação em lotes menores."
        )


def _metadata(headers: httpx.Headers) -> dict[str, str]:
    return {h: headers[h] for h in META_HEADERS if h in headers}


def _raise_upstream_error(status: int, text: str) -> None:
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        raise ValueError(f"HTTP {status}: {text[:500]}") from None

    titulo = (
        data.get("title")
        or data.get("mensagem")
        or data.get("detail")
        or "erro na API RTC"
    )
    linhas = [f"HTTP {status}: {titulo}"]
    for erro in data.get("errors") or []:
        linhas.append(
            f"- [{erro.get('code', '?')}] {erro.get('title', '')} "
            f"em {erro.get('pointer', '?')}: {erro.get('detail', '')}"
        )
    if data.get("code") and not data.get("errors"):
        linhas.append(f"- código: {data['code']}")
    raise ValueError("\n".join(linhas))


async def _post_json(url: str, payload: dict[str, Any], timeout: float = 60.0) -> tuple[Any, dict[str, str]]:
    _check_size(payload)
    async with httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=5.0)) as client:
        resp = await client.post(url, json=payload)
        meta = _metadata(resp.headers)
        if resp.is_error:
            _raise_upstream_error(resp.status_code, resp.text)
        return resp.json(), meta


async def _get_json(url: str, timeout: float = 15.0) -> Any:
    async with httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=5.0)) as client:
        resp = await client.get(url)
        if resp.is_error:
            _raise_upstream_error(resp.status_code, resp.text)
        return resp.json()


def _resultado(dados: Any, meta: dict[str, str]) -> dict[str, Any]:
    """Preserva strings monetárias e sinaliza explicitamente dados simulados."""
    out: dict[str, Any] = {"resultado": dados}
    if meta:
        out["metadados"] = meta
    aviso = meta.get("x-warning-dados-simulados")
    if aviso:
        out["aviso"] = (
            f"DADOS SIMULADOS (aviso {aviso}): alíquotas/classificações da Receita Federal "
            "ainda não estão definitivamente publicadas para esta data. "
            "Não apresente o resultado como valor tributário definitivo."
        )
    return out


# --------------------------------------------------------------------------- #
# Tools
# --------------------------------------------------------------------------- #
@mcp.tool()
async def calcular_rtc_regime_geral_com_observabilidade(
    operacao: OperacaoRegimeInput,
) -> dict[str, Any]:
    """Calcula CBS, IBS e Imposto Seletivo (regime geral, LC 214/2025).

    Usa o endpoint de observabilidade: processa cada item isoladamente e devolve
    `estadoItem` e `erros` por item com HTTP 200. É a tool preferida, pois um item
    inválido não derruba o cálculo dos demais. Valores monetários são strings.
    Datas após 2025-12-31 produzem resultado simulado (aviso no retorno).
    """
    dados, meta = await _post_json(
        f"{REGIME_URL}/api/calculadora/observabilidade/regime-geral", _dump(operacao)
    )
    return _resultado(dados, meta)


@mcp.tool()
async def calcular_rtc_regime_geral(operacao: OperacaoRegimeInput) -> dict[str, Any]:
    """Cálculo estrito do regime geral: qualquer erro de validação/negócio rejeita a operação inteira.

    Use quando o chamador quiser validação total. Para depurar itens inválidos,
    prefira `calcular_rtc_regime_geral_com_observabilidade`.
    """
    dados, meta = await _post_json(
        f"{REGIME_URL}/api/calculadora/regime-geral", _dump(operacao)
    )
    return _resultado(dados, meta)


@mcp.tool()
async def calcular_simples_nacional(operacao: OperacaoSimplesInput) -> dict[str, Any]:
    """Calcula o Simples Nacional (CBS/IBS/ISSQN) com alíquotas efetivas informadas.

    Não informar o endpoint 'assistido', que está obsoleto. Para NFS-e (`tpDoc='91'`)
    use `opSimpNac`, `regApIBSCBSSN` e `regApTribSN` e envie exatamente 1 item.
    Para documentos CRT use `CRT` e `tpRegimeIBSCBS`. O retorno traz
    `resolucaoAliquotas`, `estadoItem` por item e totais; valores são strings.
    """
    dados, meta = await _post_json(
        f"{SIMPLES_URL}/api/calculadora/observabilidade/simples-nacional/nao-assistido",
        _dump(operacao),
    )
    return _resultado(dados, meta)


@mcp.tool()
async def listar_atividades_simples_nacional(data: str) -> list[dict[str, Any]]:
    """Lista as atividades válidas do Simples Nacional em uma data (YYYY-MM-DD).

    Use antes de `calcular_simples_nacional` para escolher um `cAtivSN` válido.
    """
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", data):
        raise ValueError("`data` deve estar no formato YYYY-MM-DD")
    return await _get_json(
        f"{SIMPLES_URL}/api/calculadora/simples-nacional/atividades?data={data}"
    )


def _nome_seguro(nome: str) -> str:
    base = Path(nome).name
    base = re.sub(r"[^A-Za-z0-9._-]", "_", base) or "danfse.pdf"
    if not base.lower().endswith(".pdf"):
        base += ".pdf"
    return base


@mcp.tool()
async def gerar_danfse(
    xml: str,
    stc: int = 0,
    canhoto: bool = True,
    incluir_base64: bool = False,
    nome_arquivo: str = "danfse.pdf",
) -> dict[str, Any]:
    """Gera o DANFSe (PDF A4) a partir do XML bruto de uma NFS-e nacional.

    `stc`: 0 = válida, 1 = substituída, 2 = cancelada (marca d'água).
    Por padrão o PDF é salvo em /output e a tool devolve caminho, tamanho e SHA-256.
    Use `incluir_base64=true` somente se o cliente precisar do binário inline
    (cerca de 100 KB de contexto por PDF). O XML pode conter CNPJ/CPF: não o repita
    em mensagens nem em logs.
    """
    if stc not in (0, 1, 2):
        raise ValueError("`stc` deve ser 0 (válida), 1 (substituída) ou 2 (cancelada)")
    if not xml or not xml.strip():
        raise ValueError("`xml` é obrigatório")
    if len(xml.encode("utf-8")) > MAX_XML_BYTES:
        raise ValueError(f"`xml` excede {MAX_XML_BYTES} bytes")

    url = f"{DANFSE_URL}/api/danfse?stc={stc}&canhoto={str(canhoto).lower()}"
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(120.0, connect=5.0),
        headers={"Content-Type": "application/xml"},
    ) as client:
        resp = await client.post(url, content=xml.encode("utf-8"))

    if resp.is_error:
        _raise_upstream_error(resp.status_code, resp.text)

    pdf = resp.content
    if not pdf.startswith(b"%PDF-"):
        raise ValueError("O serviço não retornou um PDF válido")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    destino = OUTPUT_DIR / _nome_seguro(nome_arquivo)
    destino.write_bytes(pdf)

    out: dict[str, Any] = {
        "arquivo": str(destino),
        "size_bytes": len(pdf),
        "sha256": hashlib.sha256(pdf).hexdigest(),
        "content_type": resp.headers.get("content-type", "application/pdf"),
        "request_id": resp.headers.get("X-Request-Id"),
        "observacao": "PDF salvo no volume compartilhado; use incluir_base64=true para o binário.",
    }
    if incluir_base64:
        out["pdf_base64"] = base64.b64encode(pdf).decode("ascii")
    return out


@mcp.tool()
async def consultar_erro_rtc(
    codigo: str,
    origem: str = "regime_geral",
) -> dict[str, Any]:
    """Traduz um código de erro (`REG-011`, `VSN-001`, ...) para título/detalhe.

    `origem`: 'regime_geral' ou 'simples_nacional'.
    """
    if origem not in ("regime_geral", "simples_nacional"):
        raise ValueError("`origem` deve ser 'regime_geral' ou 'simples_nacional'")
    if not re.fullmatch(r"(REG|VSN)-\d{3}", codigo):
        raise ValueError("`codigo` deve ter o formato REG-NNN ou VSN-NNN")

    base = REGIME_URL if origem == "regime_geral" else SIMPLES_URL
    return await _get_json(
        f"{base}/api/calculadora/observabilidade/erros?codigo={codigo}"
    )


@mcp.tool()
async def status_rtc() -> dict[str, Any]:
    """Verifica saúde e versão dos três serviços RTC e do banco de cálculo."""

    async def checar(nome: str, url: str, timeout: float = 5.0) -> tuple[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.get(url)
                return nome, {"http_status": resp.status_code, "corpo": resp.json()}
        except Exception as exc:  # status nunca deve derrubar a tool
            return nome, {"erro": type(exc).__name__}

    resultados = await asyncio.gather(
        checar("regime_geral", f"{REGIME_METRICS_URL}/health"),
        checar("simples_nacional", f"{SIMPLES_URL}/api/versao/status"),
        checar("danfse", f"{DANFSE_URL}/health/ready"),
    )
    return dict(resultados)


# --------------------------------------------------------------------------- #
# Resources e prompt (ajudam o agente a preencher os parâmetros corretamente)
# --------------------------------------------------------------------------- #
EXEMPLO_REGIME = {
    "id": "smoke-001",
    "versao": "0.0.1",
    "dhFatoGerador": "2026-01-01T09:50:05-03:00",
    "municipio": 4314902,
    "uf": "RS",
    "tpDoc": 55,
    "itens": [
        {
            "numero": 1,
            "ncm": "24021000",
            "cst": "000",
            "cClassTrib": "000001",
            "baseCalculo": "200.00",
            "quantidade": "1",
            "unidade": "VN",
        }
    ],
}

EXEMPLO_SIMPLES = {
    "id": "op-1",
    "versao": "3.0.0",
    "data": "2027-03-15",
    "tpDoc": "91",
    "opSimpNac": "3",
    "regApIBSCBSSN": "1",
    "regApTribSN": "1",
    "aliquotasEfetivas": {
        "fatorR": True,
        "anexoIII": {"pCBSSN": "2.2154", "pIBSSN": "0.0257"},
    },
    "itens": [
        {
            "numero": 1,
            "cAtivSN": "07",
            "cClassTrib": "000001",
            "baseCalculo": "10000.00",
            "tribISSQN": "1",
            "tpRetISSQN": "1",
        }
    ],
}

EXEMPLO_XML_DANFSE = """<NFSe versao="1.00">
  <infNFSe Id="NFS123" dhProc="2026-07-14T10:00:00-03:00">
    <nNFSe>1</nNFSe><ambGer>1</ambGer><cStat>100</cStat>
    <DPS><infDPS>
      <nDPS>1</nDPS><serie>1</serie>
      <dhEmi>2026-07-14T10:00:00-03:00</dhEmi>
      <dCompet>2026-07-14</dCompet>
      <tpEmit>1</tpEmit><tpAmb>1</tpAmb>
      <serv><cServ><cTribNac>010101</cTribNac>
        <xDescServ>Servico de Teste</xDescServ></cServ></serv>
      <valores><vServPrest><vServ>100</vServ></vServPrest></valores>
    </infDPS></DPS>
    <emit><CNPJ>12345678000195</CNPJ><xNome>Prestador</xNome>
      <enderNac><cMun>3550308</cMun><CEP>01001000</CEP></enderNac></emit>
    <valores><vLiq>100</vLiq></valores>
  </infNFSe>
</NFSe>"""


@mcp.resource("rtc://regime-geral/exemplo")
def exemplo_regime_geral() -> str:
    return json.dumps(EXEMPLO_REGIME, ensure_ascii=False, indent=2)


@mcp.resource("rtc://simples-nacional/exemplo")
def exemplo_simples_nacional() -> str:
    return json.dumps(EXEMPLO_SIMPLES, ensure_ascii=False, indent=2)


@mcp.resource("rtc://danfse/exemplo-xml")
def exemplo_xml_danfse() -> str:
    return EXEMPLO_XML_DANFSE


@mcp.resource("rtc://notas-importantes")
def notas_importantes() -> str:
    return (
        "Regras para usar as calculadoras RTC:\n"
        "1. Valores monetários e alíquotas são strings; nunca convertê-los para float.\n"
        "2. cst tem 3 dígitos e cClassTrib tem 6 dígitos.\n"
        "3. ncm e nbs são mutuamente exclusivos.\n"
        "4. Fatos geradores após 2025-12-31 produzem cálculo SIMULADO; o aviso é "
        "devolvido no campo `aviso`.\n"
        "5. Prefira as tools de observabilidade: erros vêm por item, sem abortar o lote.\n"
        "6. No Simples Nacional não assistido, o chamador informa as alíquotas efetivas.\n"
        "7. PDFs são salvos em /output por padrão para preservar o contexto do agente.\n"
    )


@mcp.prompt()
def preparar_operacao_rtc(tipo: str = "regime_geral") -> str:
    """Orienta o agente a montar uma operação RTC antes de calcular."""
    if tipo == "simples_nacional":
        return (
            "Use `listar_atividades_simples_nacional` para escolher cAtivSN. "
            "Depois chame `calcular_simples_nacional` com data, tpDoc, regime e "
            "aliquotasEfetivas. Consulte `rtc://simples-nacional/exemplo`. "
            "Valores como strings; NFS-e exige exatamente 1 item."
        )
    if tipo == "danfse":
        return (
            "Obtenha o XML completo da NFS-e (raiz <NFSe>). Consulte "
            "`rtc://danfse/exemplo-xml`. Chame `gerar_danfse` com stc 0/1/2 e "
            "informe ao usuário o caminho do PDF gerado em /output."
        )
    return (
        "Consulte `rtc://regime-geral/exemplo`. Preencha id, versao, dhFatoGerador, "
        "municipio e itens. Use `calcular_rtc_regime_geral_com_observabilidade`; "
        "se houver itens com estadoItem diferente de CALCULADO/CALCULO_SIMULADO, "
        "traga os campos `code` e `pointer` dos erros. Aviso de dados simulados "
        "deve ser repassado ao usuário."
    )


# --------------------------------------------------------------------------- #
# Entrypoint
# --------------------------------------------------------------------------- #
if __name__ == "__main__":
    transport = os.getenv("MCP_TRANSPORT", "stdio").strip().lower()

    if transport in ("streamable-http", "http"):
        @mcp.custom_route("/health", methods=["GET"])
        async def health(request: Request) -> JSONResponse:
            return JSONResponse({"status": "ok"})

        # stateless_http=True evita sessões também no legado; as tools não
        # chamam o cliente, então não há canal de retorno a preservar.
        mcp.run(
            transport="streamable-http",
            host=os.getenv("HOST", "0.0.0.0"),
            port=int(os.getenv("PORT", "8000")),
            stateless_http=True,
        )
    else:
        mcp.run(transport="stdio")
