#!/usr/bin/env bash
# Testes de conformidade do servidor MCP. Pressupõe `docker compose up -d`.
set -euo pipefail

docker exec -i rtc-mcp python - <<'PY'
import asyncio
import json
import os

from mcp import StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamablehttp_client

ESPERADOS = {
    "calcular_rtc_regime_geral_com_observabilidade",
    "calcular_rtc_regime_geral",
    "calcular_simples_nacional",
    "listar_atividades_simples_nacional",
    "gerar_danfse",
    "consultar_erro_rtc",
    "status_rtc",
}

XML = "<NFSe versao='1.00'><infNFSe Id='NFS123' dhProc='2026-07-14T10:00:00-03:00'><nNFSe>1</nNFSe><ambGer>1</ambGer><cStat>100</cStat><DPS><infDPS><nDPS>1</nDPS><serie>1</serie><dhEmi>2026-07-14T10:00:00-03:00</dhEmi><dCompet>2026-07-14</dCompet><tpEmit>1</tpEmit><tpAmb>1</tpAmb><serv><cServ><cTribNac>010101</cTribNac><xDescServ>Servico de Teste</xDescServ></cServ></serv><valores><vServPrest><vServ>100</vServ></vServPrest></valores></infDPS></DPS><emit><CNPJ>12345678000195</CNPJ><xNome>Prestador</xNome><enderNac><cMun>3550308</cMun><CEP>01001000</CEP></enderNac></emit><valores><vLiq>100</vLiq></valores></infNFSe></NFSe>"


async def testar_http():
    async with streamablehttp_client("http://127.0.0.1:8000/mcp") as (r, w, _):
        async with ClientSession(r, w) as s:
            await s.initialize()
            nomes = {t.name for t in (await s.list_tools()).tools}
            assert nomes == ESPERADOS, f"tools divergentes: {nomes ^ ESPERADOS}"
            print("streamable-http: 7 tools OK")

            resp = await s.call_tool("calcular_rtc_regime_geral_com_observabilidade", {
                "operacao": {
                    "id": "mcp-smoke", "versao": "0.0.1",
                    "dhFatoGerador": "2026-01-01T09:50:05-03:00",
                    "municipio": 4314902,
                    "itens": [{"numero": 1, "ncm": "24021000", "cst": "000",
                               "cClassTrib": "000001", "baseCalculo": "200.00"}],
                }
            })
            dados = json.loads(resp.content[0].text)
            item = dados["resultado"]["objetos"][0]
            bc = item["tribCalc"]["IBSCBS"]["gIBSCBS"]
            assert bc["vBC"] == "200.00" and bc["gCBS"]["vCBS"] == "1.80", bc
            assert dados["metadados"]["X-CALC-DB-VERSION"] == "V0074", dados["metadados"]
            print("streamable-http: calculo golden OK")

            resp = await s.call_tool("gerar_danfse", {
                "xml": XML, "stc": 0, "canhoto": True,
            })
            pdf = json.loads(resp.content[0].text)
            assert pdf["size_bytes"] > 1000, pdf
            assert len(pdf["sha256"]) == 64, pdf
            assert "pdf_base64" not in pdf, "base64 nao deve vir por padrao"
            print(f"streamable-http: PDF {pdf['size_bytes']} bytes OK")


async def testar_stdio():
    params = StdioServerParameters(
        command="python",
        args=["/app/server.py"],
        env={**os.environ, "MCP_TRANSPORT": "stdio"},
    )
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            nomes = {t.name for t in (await s.list_tools()).tools}
            assert nomes == ESPERADOS, f"stdio tools divergentes: {nomes ^ ESPERADOS}"
            print("stdio: 7 tools OK")


async def main():
    await testar_http()
    await testar_stdio()
    print("Todos os testes MCP passaram.")


asyncio.run(main())
PY
