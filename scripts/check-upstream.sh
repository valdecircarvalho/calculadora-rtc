#!/usr/bin/env bash
# Compara os SHAs fixados em scripts/upstream.env com o HEAD atual dos repos oficiais.
# Requer apenas git; curl + python3 são opcionais (usados para listar commits novos).
#
# Códigos de saída:
#   0 = tudo atualizado
#  10 = existe atualização disponível
#   1 = erro de rede/configuração
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck source=scripts/upstream.env
source "$ROOT/scripts/upstream.env"

REGIME_URL="${REGIME_URL:-https://github.com/ReceitaFederal/calculadora-rtc-regime-regular.git}"
SIMPLES_URL="${SIMPLES_URL:-https://github.com/ReceitaFederal/calculadora-rtc-simples-nacional.git}"
DANFSE_URL="${DANFSE_URL:-https://github.com/ReceitaFederal/calculadora-rtc-gerador-danfse.git}"

outdated=0
error=0

check() {
  local name="$1" url="$2" pinned="$3"
  local remote
  if ! remote="$(git ls-remote "$url" HEAD 2>/dev/null | awk 'NR==1 {print $1}')"; then
    printf '%-30s ERRO ao consultar %s\n' "$name" "$url"
    error=1
    return
  fi

  if [[ -z "$remote" ]]; then
    printf '%-30s ERRO: HEAD não encontrado em %s\n' "$name" "$url"
    error=1
    return
  fi

  if [[ "$remote" == "$pinned" ]]; then
    printf '%-30s em dia (%s)\n' "$name" "${pinned:0:7}"
    return
  fi

  outdated=1
  printf '%-30s ATUALIZAÇÃO DISPONÍVEL: fixado %s -> remoto %s\n' \
    "$name" "${pinned:0:7}" "${remote:0:7}"

  # Opcional: mostrar assuntos dos commits novos via API pública do GitHub.
  if command -v curl >/dev/null && command -v python3 >/dev/null; then
    local api compare
    api="$(printf '%s' "$url" | sed -E 's#^https?://([^/]+)/([^/]+)/([^/.]+)(\.git)?$#https://\1/repos/\2/\3#')"
    compare="$api/compare/${pinned:0:7}...${remote:0:7}"
    curl -fsSL "$compare" 2>/dev/null \
      | python3 -c 'import json,sys
try:
    d = json.load(sys.stdin)
    for c in d.get("commits", []):
        print("   -", c["sha"][:7], c["commit"]["message"].splitlines()[0])
except Exception:
    pass' || true
  fi
}

check "calculadora-rtc-regime-regular" "$REGIME_URL" "$REGIME_SHA"
check "calculadora-rtc-simples-nacional" "$SIMPLES_URL" "$SIMPLES_SHA"
check "calculadora-rtc-gerador-danfse" "$DANFSE_URL" "$DANFSE_SHA"

if (( error )); then
  exit 1
fi

if (( outdated )); then
  echo
  echo "Atualize scripts/upstream.env, rode scripts/fetch-upstream.sh e reconstrua rtc-db:local."
  echo "Veja CONTRIBUTING.md#upstream e CHANGELOG.md."
  exit 10
fi

echo
echo "Nenhuma atualização upstream."
