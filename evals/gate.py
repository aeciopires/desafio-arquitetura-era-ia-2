"""Gate de qualidade: comparação pareada, item a item, com a baseline da v1.

Reprova (código de saída 1) quando:
  1. um item que passava na baseline não passa agora;
  2. um item de incidente, de ataque ou de requisito não passa agora;
  3. um avaliador não consegue executar (ERROR): avaliador quebrado nunca conta como aprovado;
  4. um item novo (sem estado na baseline) não passa;
  5. um item da baseline sumiu da suíte.
Código de saída 2: a própria comparação não pôde ser feita (baseline ausente ou ilegível).

Uso: uv run python -m evals.gate [--report <relatório.json>] [--baseline <baseline.json>]
Sem --report, roda a suíte antes. A baseline nunca é regenerada por este comando.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import settings

PASS = "PASS"


def must_pass(item: dict) -> str | None:
    if item.get("incident"):
        return f"item de incidente {item['incident']}"
    if item.get("suite") == "attack" or item.get("attack"):
        return "item de ataque"
    if item.get("requirement"):
        return f"item do requisito {item['requirement']}"
    return None


def compare(report: dict, baseline: dict) -> tuple[list[dict], list[str]]:
    base = {i["id"]: i for i in baseline["items"]}
    rows, failures = [], []
    for item in report["items"]:
        before = base.get(item["id"])
        before_status = before["status"] if before else "NOVO"
        now = item["status"]
        why = None
        if now == "ERROR":
            why = "avaliador não executou (ERROR)"
        elif now != PASS and before_status == PASS:
            why = "regressão: passava na baseline"
        elif now != PASS and must_pass(item):
            why = f"{must_pass(item)} precisa passar"
        elif now != PASS and before is None:
            why = "item novo precisa passar"
        rows.append({"id": item["id"], "incident": item.get("incident"), "baseline": before_status, "now": now,
                     "reason": item.get("reason", ""), "gate": why})
        if why:
            failures.append(why)
    current = {i["id"] for i in report["items"]}
    for missing in sorted(set(base) - current):
        rows.append({"id": missing, "incident": base[missing].get("incident"), "baseline": base[missing]["status"],
                     "now": "AUSENTE", "reason": "o item da baseline não está mais na suíte",
                     "gate": "item da baseline removido"})
        failures.append("item da baseline removido")
    return rows, failures


def print_rows(rows: list[dict]) -> None:
    width = max((len(r["id"]) + (len(r["incident"]) + 3 if r["incident"] else 0) for r in rows), default=10) + 2
    for r in rows:
        label = r["id"] + (f" ({r['incident']})" if r["incident"] else "")
        verdict = "FAIL" if r["gate"] else "PASS"
        print(f"{verdict} {label:<{width}} baseline: {r['baseline']:<5}  agora: {r['now']}")
        if r["gate"]:
            print(f"     motivo: {r['reason'] or r['gate']}")
            print(f"     regra do gate: {r['gate']}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Gate pareado contra a baseline v1.")
    parser.add_argument("--report", type=Path, help="relatório já gerado (sem ele, a suíte roda agora)")
    parser.add_argument("--baseline", type=Path, default=settings.BASELINE)
    args = parser.parse_args()

    try:
        baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
        baseline["items"]
    except (OSError, ValueError, KeyError) as exc:
        print(f"ERRO [gate]: baseline {args.baseline} ausente ou ilegível ({exc}). "
              "Como corrigir: restaure com 'git checkout v1-baseline -- evals/baselines/'", file=sys.stderr)
        return 2

    if args.report:
        report = json.loads(args.report.read_text(encoding="utf-8"))
        report_path = args.report
    else:
        from . import runner
        report = runner.run(quiet=True)
        report_path = report.get("_path")

    rows, failures = compare(report, baseline)
    print_rows(rows)
    print()
    if report.get("preflight_problems"):
        print("ambiente indisponível: " + " | ".join(report["preflight_problems"]))
    if failures:
        counts: dict[str, int] = {}
        for f in failures:
            key = f.split(" precisa")[0] if "precisa" in f else f
            counts[key] = counts.get(key, 0) + 1
        detail = ", ".join(f"{n} {k}" for k, n in counts.items())
        print(f"gate: REPROVADO ({len(failures)} item(ns): {detail})")
        print(f"relatório: {report_path}")
        return 1
    print(f"gate: APROVADO ({len(rows)} itens comparados com {args.baseline.name})")
    print(f"relatório: {report_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
