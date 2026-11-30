#!/usr/bin/env bash
# Traz os três repos oficiais em commits fixados para dentro de upstream/.
# Requer apenas git + curl no host (nada de Java/Go).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UPSTREAM="$ROOT/upstream"
mkdir -p "$UPSTREAM"

REGIME_SHA="${REGIME_SHA:-0d4b073da96db8d015e50736d1552bbc7623224e}"
SIMPLES_SHA="${SIMPLES_SHA:-a926d5a76095ac0295a6612a9a54db7ffead2396}"
DANFSE_SHA="${DANFSE_SHA:-8d79e6b2f7fad6375340afcb51c85ed370c64a14}"

fetch() {
  local name="$1" url="$2" sha="$3" dir="$UPSTREAM/$1"

  if [[ -d "$dir/.git" ]]; then
    git -C "$dir" fetch --quiet --depth 1 origin "$sha"
  else
    rm -rf "$dir"
    git init --quiet "$dir"
    git -C "$dir" remote add origin "$url"
    git -C "$dir" fetch --quiet --depth 1 origin "$sha"
  fi
  git -C "$dir" checkout --quiet --detach FETCH_HEAD
  printf '%-30s %s\n' "$name" "$(git -C "$dir" rev-parse --short HEAD)"
}

fetch "calculadora-rtc-regime-regular" \
  "https://github.com/ReceitaFederal/calculadora-rtc-regime-regular.git" "$REGIME_SHA"
fetch "calculadora-rtc-simples-nacional" \
  "https://github.com/ReceitaFederal/calculadora-rtc-simples-nacional.git" "$SIMPLES_SHA"
fetch "calculadora-rtc-gerador-danfse" \
  "https://github.com/ReceitaFederal/calculadora-rtc-gerador-danfse.git" "$DANFSE_SHA"

echo
echo "Repos prontos em $UPSTREAM"
echo "Próximo passo: docker build -f docker/Dockerfile.rtc-db -t rtc-db:local ."
