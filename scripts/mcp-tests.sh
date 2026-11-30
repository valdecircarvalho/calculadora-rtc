#!/usr/bin/env bash
# Testes de conformidade do servidor MCP. Pressupõe `docker compose up -d`.
set -euo pipefail

docker exec -i rtc-mcp python - <<'PY'
import json
import os
import urllib.request

import anyio
from mcp import Client, StdioServerParameters

ESPERADOS = {
    "calcular_rtc_regime_geral_com_observabilidade",
    "calcular_rtc_regime_geral",
    "calcular_simples_nacional",
    "listar_atividades_simples_nacional",
    "gerar_danfse",
    "consultar_erro_rtc",
    "status_rtc",
}
RECURSOS = {
    "rtc://regime-geral/exemplo",
    "rtc://simples-nacional/exemplo",
    "rtc://danfse/exemplo-xml",
    "rtc://notas-importantes",
}
URL = "http://127.0.0.1:8000/mcp"
XML = "<NFSe versao='1.00'><infNFSe Id='NFS123' dhProc='2026-07-14T10:00:00-03:00'><nNFSe>1</nNFSe><ambGer>1</ambGer><cStat>100</cStat><DPS><infDPS><nDPS>1</nDPS><serie>1</serie><dhEmi>2026-07-14T10:00:00-03:00</dhEmi><dCompet>2026-07-14</dCompet><tpEmit>1</tpEmit><tpAmb>1</tpAmb><serv><cServ><cTribNac>010101</cTribNac><xDescServ>Servico de Teste</xDescServ></cServ></serv><valores><vServPrest><vServ>100</vServ></vServPrest></valores></infDPS></DPS><emit><CNPJ>12345678000195</CNPJ><xNome>Prestador</xNome><enderNac><cMun>3550308</cMun><CEP>01001000</CEP></enderNac></emit><valores><vLiq>100</vLiq></valores></infNFSe></NFSe>"


def _json_da_tool(resposta):
    assert not resposta.is_error, resposta.content
    bloco = resposta.content[0]
    assert getattr(bloco, "type", None) == "text", bloco
    return json.loads(bloco.text)


async def _validar_moderno(cliente, canal):
    # 2026-07-28: descobrimento no lugar do initialize, sem sessão.
    assert cliente.protocol_version == "2026-07-28", cliente.protocol_version
    descoberta = cliente.session.discover_result
    assert descoberta is not None, "servidor não respondeu server/discover"
    assert "2026-07-28" in descoberta.supported_versions, descoberta
    assert descoberta.ttl_ms is not None, descoberta
    assert descoberta.cache_scope in ("public", "private"), descoberta
    assert descoberta.result_type == "complete", descoberta
    meta = descoberta.meta or {}
    assert meta.get("io.modelcontextprotocol/serverInfo", {}).get("name") == "rtc", meta

    nomes = {t.name for t in (await cliente.list_tools()).tools}
    assert nomes == ESPERADOS, f"{canal}: tools divergentes: {nomes ^ ESPERADOS}"
    uris = {str(r.uri) for r in (await cliente.list_resources()).resources}
    assert uris == RECURSOS, f"{canal}: recursos divergentes: {uris ^ RECURSOS}"
    print(f"{canal}: 2026-07-28, server/discover, 7 tools e 4 resources OK")


async def testar_http():
    with urllib.request.urlopen("http://127.0.0.1:8000/health", timeout=5) as resp:
        assert json.load(resp)["status"] == "ok"

    async with Client(URL) as cliente:
        await _validar_moderno(cliente, "streamable-http")

        resposta = await cliente.call_tool(
            "calcular_rtc_regime_geral_com_observabilidade",
            {
                "operacao": {
                    "id": "mcp-smoke",
                    "versao": "0.0.1",
                    "dhFatoGerador": "2026-01-01T09:50:05-03:00",
                    "municipio": 4314902,
                    "itens": [
                        {
                            "numero": 1,
                            "ncm": "24021000",
                            "cst": "000",
                            "cClassTrib": "000001",
                            "baseCalculo": "200.00",
                        }
                    ],
                }
            },
        )
        dados = _json_da_tool(resposta)
        item = dados["resultado"]["objetos"][0]
        bc = item["tribCalc"]["IBSCBS"]["gIBSCBS"]
        assert bc["vBC"] == "200.00" and bc["gCBS"]["vCBS"] == "1.80", bc
        assert dados["metadados"]["X-CALC-DB-VERSION"] == "V0074", dados["metadados"]
        info = (resposta.meta or {}).get("io.modelcontextprotocol/serverInfo", {})
        assert info.get("name") == "rtc", info
        print("streamable-http: calculo golden e _meta do servidor OK")

        resposta = await cliente.call_tool(
            "gerar_danfse", {"xml": XML, "stc": 0, "canhoto": True}
        )
        pdf = _json_da_tool(resposta)
        assert pdf["size_bytes"] > 1000, pdf
        assert len(pdf["sha256"]) == 64, pdf
        assert "pdf_base64" not in pdf, "base64 nao deve vir por padrao"
        print(f"streamable-http: PDF {pdf['size_bytes']} bytes OK")


async def testar_legado():
    # O mesmo app também atende clientes 2025-11-25 (initialize + sessão).
    async with Client(URL, mode="legacy") as cliente:
        assert cliente.protocol_version == "2025-11-25", cliente.protocol_version
        nomes = {t.name for t in (await cliente.list_tools()).tools}
        assert nomes == ESPERADOS, f"legado: tools divergentes: {nomes ^ ESPERADOS}"
        resposta = await cliente.call_tool("status_rtc")
        dados = _json_da_tool(resposta)
        assert set(dados) == {"regime_geral", "simples_nacional", "danfse"}, dados
        assert dados["simples_nacional"]["corpo"]["versaoDbLocal"] == "V0074", dados
        print("streamable-http: cliente legado 2025-11-25 OK")


async def testar_stdio():
    params = StdioServerParameters(
        command="python",
        args=["/app/server.py"],
        env={**os.environ, "MCP_TRANSPORT": "stdio"},
    )
    async with Client(params) as cliente:
        await _validar_moderno(cliente, "stdio")


async def main():
    await testar_http()
    await testar_legado()
    await testar_stdio()
    print("Todos os testes MCP passaram.")


anyio.run(main)
PY
