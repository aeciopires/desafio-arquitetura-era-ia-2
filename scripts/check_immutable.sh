#!/usr/bin/env bash
# Confere que os diretórios intocáveis do desafio não mudaram desde o commit inicial.
set -u
. "$(dirname "$0")/lib.sh"
BASE_COMMIT="${BASE_COMMIT:-465b4ef}"
PATHS="provider-fake hr-fake edge incidents app/knowledge_base"
if ! git rev-parse -q --verify "$BASE_COMMIT^{commit}" >/dev/null; then
  fail check-immutable "commit base $BASE_COMMIT não encontrado" "clone raso (shallow)" "git fetch --unshallow ou defina BASE_COMMIT"; exit 1
fi
changed="$(git diff --name-only "$BASE_COMMIT" -- $PATHS; git ls-files --others --exclude-standard -- $PATHS)"
if [ -n "$changed" ]; then
  fail check-immutable "arquivos intocáveis alterados:" "$changed" "git checkout $BASE_COMMIT -- <arquivo>"; exit 1
fi
ok check-immutable "$PATHS sem alterações desde $BASE_COMMIT"
