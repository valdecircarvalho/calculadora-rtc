#!/usr/bin/env bash
# Smoke tests da Fase 1: pressupõe `docker compose up -d` já rodando.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

printf '%s\n' '--- health'
curl -fsS http://localhost:19101/health >/dev/null && echo 'regime-general: OK'
curl -fsS http://localhost:18082/api/versao >/dev/null && echo 'simples-nacional: OK'
curl -fsS http://localhost:18090/health/live >/dev/null && echo 'danfse: OK'
curl -fsS http://localhost:18000/health >/dev/null && echo 'mcp: OK'

printf '%s\n' '--- golden: regime geral'
curl -fsS -X POST http://localhost:18080/api/calculadora/observabilidade/regime-geral \
  -H 'Content-Type: application/json' \
  -d '{"id":"smoke","versao":"0.0.1","dhFatoGerador":"2026-01-01T09:50:05-03:00","municipio":4314902,"itens":[{"numero":1,"ncm":"24021000","cst":"000","cClassTrib":"000001","baseCalculo":200,"quantidade":1,"unidade":"VN"}]}' \
  > "$TMP/regime.json"
python3 - "$TMP/regime.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
g = d["objetos"][0]["tribCalc"]["IBSCBS"]["gIBSCBS"]
assert g["vBC"] == "200.00" and g["gCBS"]["vCBS"] == "1.80", g
print("vBC=200.00 vCBS=1.80: OK")
PY

printf '%s\n' '--- golden: simples nacional'
curl -fsS -X POST http://localhost:18082/api/calculadora/observabilidade/simples-nacional/nao-assistido \
  -H 'Content-Type: application/json' \
  -d '{"id":"op-1","versao":"3.0.0","data":"2027-03-15","tpDoc":"91","opSimpNac":"3","regApIBSCBSSN":"1","regApTribSN":"1","aliquotasEfetivas":{"fatorR":true,"anexoIII":{"pCBSSN":"2.2154","pIBSSN":"0.0257"}},"itens":[{"numero":1,"cAtivSN":"07","cClassTrib":"000001","baseCalculo":"10000.00","tribISSQN":"1","tpRetISSQN":"1"}]}' \
  > "$TMP/simples.json"
python3 - "$TMP/simples.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
t = d["objetos"][0]["tribCalc"]
assert t["vCBSSN"] == "222.00" and t["vIBSSN"] == "3.00" and t["totalItem"] == "225.00", t
print("vCBSSN=222.00 vIBSSN=3.00 totalItem=225.00: OK")
PY

printf '%s\n' '--- golden: DANFSe'
cat > "$TMP/nfse.xml" <<'XML'
<NFSe versao="1.00"><infNFSe Id="NFS123" dhProc="2026-07-14T10:00:00-03:00"><nNFSe>1</nNFSe><ambGer>1</ambGer><cStat>100</cStat><DPS><infDPS><nDPS>1</nDPS><serie>1</serie><dhEmi>2026-07-14T10:00:00-03:00</dhEmi><dCompet>2026-07-14</dCompet><tpEmit>1</tpEmit><tpAmb>1</tpAmb><serv><cServ><cTribNac>010101</cTribNac><xDescServ>Servico de Teste</xDescServ></cServ></serv><valores><vServPrest><vServ>100</vServ></vServPrest></valores></infDPS></DPS><emit><CNPJ>12345678000195</CNPJ><xNome>Prestador</xNome><enderNac><cMun>3550308</cMun><CEP>01001000</CEP></enderNac></emit><valores><vLiq>100</vLiq></valores></infNFSe></NFSe>
XML
curl -fsS -X POST 'http://localhost:18090/api/danfse?stc=0&canhoto=true' \
  -H 'Content-Type: application/xml' --data-binary @"$TMP/nfse.xml" -o "$TMP/danfse.pdf"
python3 - "$TMP/danfse.pdf" <<'PY'
import sys
b = open(sys.argv[1], "rb").read()
assert b.startswith(b"%PDF-"), "não é PDF"
print(f"PDF {len(b)} bytes: OK")
PY

printf '%s\n' 'Todos os smoke tests passaram.'
