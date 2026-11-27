#!/usr/bin/env bash
# Valida todos os diagramas Mermaid dos .md do repositório renderizando cada um com a imagem
# oficial do mermaid-cli (Docker). Um diagrama com erro de sintaxe falha com o arquivo e o bloco.
set -u
. "$(dirname "$0")/lib.sh"

IMAGE="${MERMAID_CLI_IMAGE:-minlag/mermaid-cli:12.0.1}"
WORK=".mermaid-tmp"
EXCLUDE='^(provider-fake|hr-fake|edge|incidents|app/knowledge_base|\.venv)/'

if ! docker info >/dev/null 2>&1; then
  fail docs-check "Docker indisponível para validar os diagramas" "daemon parado (ou Colima parado no macOS)" \
    "inicie o Docker (Ubuntu: sudo systemctl start docker; macOS: colima start)"
  exit 1
fi

mkdir -p "$WORK"
find "$WORK" -mindepth 1 -maxdepth 1 -name '*.mmd' -delete
find "$WORK" -mindepth 1 -maxdepth 1 -name '*.svg' -delete

count=0
while IFS= read -r file; do
  [[ "$file" =~ $EXCLUDE ]] && continue
  # Extrai cada bloco ```mermaid para <arquivo>__<n>.mmd, guardando a linha de início.
  count=$((count + $(awk -v base="$WORK/$(echo "$file" | tr '/' '_')" '
    /^```mermaid[[:space:]]*$/ { n++; inblock=1; out=sprintf("%s__%02d_L%d.mmd", base, n, NR); next }
    inblock && /^```[[:space:]]*$/ { inblock=0; close(out); next }
    inblock { print > out }
    END { print n+0 }' "$file")))
done < <(git ls-files --cached --others --exclude-standard '*.md')

if [ "$count" -eq 0 ]; then
  warn docs-check "nenhum diagrama Mermaid encontrado"
  exit 0
fi

echo "Validando $count diagrama(s) Mermaid com $IMAGE ..."
# Um container só para todos os diagramas; cada falha mostra o arquivo de origem.
docker run --rm -u "$(id -u):$(id -g)" -v "$PWD/$WORK:/data" --entrypoint sh "$IMAGE" -c '
  status=0
  for f in /data/*.mmd; do
    if ! /home/mermaidcli/node_modules/.bin/mmdc -p /puppeteer-config.json -q -i "$f" -o "${f%.mmd}.svg" >/data/.log 2>&1; then
      echo "ERRO [docs-check]: diagrama inválido: $(basename "$f")"; sed -n "1,15p" /data/.log; status=1
    fi
  done
  exit $status'
status=$?
if [ $status -ne 0 ]; then
  fail docs-check "há diagrama(s) Mermaid inválido(s)" \
    "erro de sintaxe; o nome indica o arquivo (com / trocado por _), o número do bloco e a linha (L<n>)" \
    "corrija o bloco e rode make docs-check de novo"
  exit 1
fi
ok docs-check "$count diagrama(s) Mermaid válidos"
