#!/usr/bin/env bash
# Funções comuns dos scripts: mensagens padronizadas com causa provável e correção.
RED=$'\033[31m'; GREEN=$'\033[32m'; YELLOW=$'\033[33m'; RESET=$'\033[0m'
[ -t 1 ] || { RED=""; GREEN=""; YELLOW=""; RESET=""; }

ok()   { printf '%sOK%s   [%s] %s\n' "$GREEN" "$RESET" "$1" "$2"; }
warn() { printf '%sAVISO%s [%s] %s\n' "$YELLOW" "$RESET" "$1" "$2"; }
# fail <etapa> <o que falhou> <causa provável> <como corrigir>
fail() {
  printf '%sERRO%s [%s]: %s\n' "$RED" "$RESET" "$1" "$2" >&2
  printf '      Causa provável: %s\n' "$3" >&2
  printf '      Como corrigir: %s\n' "$4" >&2
}
