#!/usr/bin/env bash
# Confere se o sistema operacional do host é suportado pelo projeto.
# Suportados: Ubuntu 22.04, 24.04 e 26.04 (amd64) e macOS (amd64 e arm64, com Colima).
set -u
. "$(dirname "$0")/lib.sh"

SUPPORTED_UBUNTU="22.04 24.04 26.04"
kernel="$(uname -s)"
arch="$(uname -m)"

case "$kernel" in
  Linux)
    if [ ! -r /etc/os-release ]; then
      fail check-os "não foi possível ler /etc/os-release" "distribuição Linux sem os-release" \
        "use Ubuntu $SUPPORTED_UBUNTU (amd64)"; exit 1
    fi
    . /etc/os-release
    if [ "${ID:-}" != "ubuntu" ]; then
      fail check-os "distribuição detectada: ${PRETTY_NAME:-desconhecida}" "apenas Ubuntu é suportado no Linux" \
        "use Ubuntu $SUPPORTED_UBUNTU (amd64); veja REQUIREMENTS.md"; exit 1
    fi
    case " $SUPPORTED_UBUNTU " in
      *" ${VERSION_ID:-} "*) ;;
      *) fail check-os "Ubuntu ${VERSION_ID:-?} não suportado" "versões suportadas: $SUPPORTED_UBUNTU" \
           "atualize para uma versão suportada ou rode em uma VM com Ubuntu suportado"; exit 1 ;;
    esac
    if [ "$arch" != "x86_64" ]; then
      fail check-os "arquitetura $arch no Ubuntu" "no Ubuntu só amd64 (x86_64) é suportado" \
        "use um host amd64"; exit 1
    fi
    ok check-os "Ubuntu ${VERSION_ID} ($arch) suportado"
    echo "OS=ubuntu"
    ;;
  Darwin)
    case "$arch" in
      x86_64|arm64) ok check-os "macOS $(sw_vers -productVersion 2>/dev/null || echo '?') ($arch) suportado"; echo "OS=macos" ;;
      *) fail check-os "arquitetura $arch no macOS" "suportados: x86_64 (Intel) e arm64 (Apple Silicon)" \
           "use um Mac Intel ou Apple Silicon"; exit 1 ;;
    esac
    ;;
  *)
    fail check-os "sistema $kernel não suportado" "suportados: Ubuntu $SUPPORTED_UBUNTU (amd64) e macOS (amd64/arm64)" \
      "veja REQUIREMENTS.md"; exit 1 ;;
esac
