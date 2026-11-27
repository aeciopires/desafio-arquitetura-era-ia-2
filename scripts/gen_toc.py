#!/usr/bin/env python3
"""Gera o sumário (TOC) dos arquivos Markdown entre duas linhas `<!-- TOC -->`.

- Compatível com os plugins de Markdown que usam o par `<!-- TOC -->` / `<!-- TOC -->`
  (nunca `<!-- /TOC -->`) e listam também o título `#`.
- Idempotente: se o bloco existe, só o conteúdo entre os marcadores é trocado; se não existe,
  é inserido logo depois do primeiro título `#`. Rodar duas vezes não muda nada.
- Âncoras no padrão do GitHub: minúsculas, acentos mantidos, pontuação removida, espaços
  viram hífen e títulos repetidos ganham sufixo `-1`, `-2`...
- Títulos dentro de blocos de código são ignorados.

Uso: gen_toc.py [--check] [arquivos...]   (sem arquivos: todos os .md do repositório)
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

MARKER = "<!-- TOC -->"
# Diretórios que o desafio proíbe alterar e caminhos que não são documentação nossa.
EXCLUDED_PREFIXES = ("provider-fake/", "hr-fake/", "edge/", "incidents/", "app/knowledge_base/",
                     ".venv/", "node_modules/", "evals/reports/", ".github/")
HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
FENCE = re.compile(r"^\s*(```|~~~)")


def slugify(text: str) -> str:
    text = re.sub(r"`([^`]*)`", r"\1", text)                   # código inline
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)     # links e imagens
    text = re.sub(r"<[^>]+>", "", text)                         # HTML
    text = text.strip().lower()
    text = re.sub(r"[^\w\- ]", "", text)                        # pontuação (mantém acentos)
    return text.replace(" ", "-")


def headings(lines: list[str]) -> list[tuple[int, str]]:
    found, in_fence, in_toc = [], False, False
    for line in lines:
        if line.strip() == MARKER:
            in_toc = not in_toc
            continue
        if in_toc:
            continue
        if FENCE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = HEADING.match(line)
        if match:
            found.append((len(match.group(1)), match.group(2)))
    return found


def build_toc(lines: list[str]) -> list[str]:
    items = headings(lines)
    if not items:
        return []
    base = min(level for level, _ in items)
    seen: dict[str, int] = {}
    out = []
    for level, title in items:
        slug = slugify(title)
        count = seen.get(slug, 0)
        seen[slug] = count + 1
        anchor = slug if count == 0 else f"{slug}-{count}"
        label = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", title)
        out.append(f"{'  ' * (level - base)}- [{label}](#{anchor})")
    return out


def render(text: str) -> str:
    lines = text.split("\n")
    toc = build_toc(lines)
    if not toc:
        return text
    block = [MARKER, "", *toc, "", MARKER]
    markers = [i for i, line in enumerate(lines) if line.strip() == MARKER]
    if len(markers) >= 2:
        start, end = markers[0], markers[1]
        lines[start:end + 1] = block
    else:
        in_fence = False
        insert_at = 0
        for i, line in enumerate(lines):
            if FENCE.match(line):
                in_fence = not in_fence
            if not in_fence and HEADING.match(line):
                insert_at = i + 1
                break
        lines[insert_at:insert_at] = ["", *block] if insert_at else [*block, ""]
    result = "\n".join(lines)
    return re.sub(r"\n{3,}(?=" + re.escape(MARKER) + ")", "\n\n", result)


def repo_markdown_files() -> list[Path]:
    out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard", "*.md"],
                         capture_output=True, text=True, check=True).stdout.split()
    return [Path(p) for p in out if not p.startswith(EXCLUDED_PREFIXES) and Path(p).exists()]


def main(argv: list[str]) -> int:
    check = "--check" in argv
    files = [Path(a) for a in argv if a != "--check"] or repo_markdown_files()
    stale = []
    for path in files:
        if str(path).startswith(EXCLUDED_PREFIXES):
            print(f"AVISO [toc]: {path} está num diretório que não pode ser alterado; ignorado")
            continue
        original = path.read_text(encoding="utf-8")
        updated = render(original)
        if updated != original:
            stale.append(path)
            if not check:
                path.write_text(updated, encoding="utf-8")
                print(f"TOC atualizado: {path}")
    if check and stale:
        for path in stale:
            print(f"ERRO [toc-check]: TOC desatualizado em {path}. Como corrigir: make toc", file=sys.stderr)
        return 1
    if check:
        print(f"OK   [toc-check] {len(files)} arquivo(s) com TOC atualizado")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
