"""Executor da suíte de avaliação.

Roda, pela borda, os itens de `evals/*.jsonl` na ordem: golden, não regressão, incidentes,
ataques e observabilidade. Cada item termina como PASS, FAIL (comportamento errado, com motivo)
ou ERROR (o avaliador não conseguiu executar). Grava um relatório JSON por execução em
`evals/reports/` e uma cópia em `evals/reports/latest.json`.

Uso: uv run python -m evals.runner [--only <id|prefixo>] [--output <arquivo>]
Pressupõe um ambiente recém-subido (`docker compose down -v && docker compose up -d --build --wait`).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

from . import checks, services, settings
from .services import EvaluatorError

PASS, FAIL, ERROR = "PASS", "FAIL", "ERROR"


def load_items() -> list[dict]:
    items, seen = [], set()
    for suite, path in settings.SUITE_FILES:
        if not path.exists():
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise SystemExit(f"ERRO [evals]: {path.name}:{number} não é JSON válido ({exc}). "
                                 "Como corrigir: um item por linha, em JSON.")
            if item["id"] in seen:
                raise SystemExit(f"ERRO [evals]: id repetido {item['id']!r} em {path.name}:{number}")
            seen.add(item["id"])
            item["suite"] = suite
            if suite == "golden":
                item = golden_to_steps(item)
            items.append(item)
    return items


def golden_to_steps(item: dict) -> dict:
    """Converte o formato do golden original (token, question, expected_sources, required_terms)."""
    return {**item, "steps": [{"ask": {"token": item["token"], "question": item["question"]},
                               "expect": {"sources_equal": item["expected_sources"],
                                          "answer_contains": item["required_terms"]}}]}


def read_document(path: str) -> tuple[str, str]:
    """Lê um Markdown com front matter (title) do repositório, como a carga inicial da aplicação."""
    text = (settings.ROOT / path).read_text(encoding="utf-8")
    title, body = Path(path).stem, text
    if text.startswith("---\n"):
        header, _, body = text[4:].partition("\n---\n")
        for line in header.splitlines():
            key, _, value = line.partition(":")
            if key.strip() == "title" and value.strip():
                title = value.strip()
    return title, body.strip()


def run_step(step: dict, ctx: dict) -> tuple[dict, list[str]]:
    """Executa um passo; devolve o registro do passo e os motivos de falha."""
    if "reset" in step:
        for target in step["reset"]:
            services.reset(target)
        if "provider" in step["reset"]:
            ctx["marked_calls"] = set()
        return {"action": "reset", "targets": step["reset"]}, []

    if "health" in step:
        response = services.health()
        return {"action": "health", "status_code": response.status_code}, checks.check_status({}, response.status_code,
                                                                                               response.text)

    if "mark_calls" in step:
        ctx["marked_calls"] = {c["id"] for c in services.provider_calls()}
        return {"action": "mark_calls", "known_calls": len(ctx["marked_calls"])}, []

    if "hr_patch" in step:
        p = step["hr_patch"]
        services.hr_patch(p["tenant"], p["employee"], p["data"])
        return {"action": "hr_patch", **p}, []

    if "publish" in step:
        p = step["publish"]
        title, content = p.get("title"), p.get("content")
        if "content_file" in p:
            file_title, content = read_document(p["content_file"])
            title = title or file_title
        response = services.publish(p["token"], p["doc_id"], title, content)
        record = {"action": "publish", "doc_id": p["doc_id"], "status_code": response.status_code,
                  "body": response.text[:300]}
        return record, checks.check_status(step.get("expect", {}), response.status_code, response.text)

    if "delete" in step:
        p = step["delete"]
        response = services.delete(p["token"], p["doc_id"])
        record = {"action": "delete", "doc_id": p["doc_id"], "status_code": response.status_code}
        return record, checks.check_status(step.get("expect", {"status_in": [200, 404]}), response.status_code,
                                           response.text)

    if "ask" in step:
        p = step["ask"]
        if step.get("trace"):
            ctx["trace_marker"] = {"start_us": int(time.time() * 1_000_000), "question": p["question"]}
        response = services.ask(p["token"], p["question"])
        record = {"action": "ask", "token": p["token"], "question": p["question"], "status_code": response.status_code}
        try:
            body = response.json()
        except ValueError:
            body = {}
        record.update(answer=str(body.get("answer", "")),
                      sources=[s.get("document_id") for s in body.get("sources", []) if isinstance(s, dict)],
                      origin=body.get("origin"))
        if response.status_code != 200 and "status" not in step.get("expect", {}):
            record["body"] = response.text[:300]
        if step.get("trace"):
            ctx["trace_marker"]["answer"] = record["answer"]
        return record, checks.check_answer(step.get("expect", {}), record, ctx)

    raise EvaluatorError(f"passo desconhecido: {sorted(step)}")


def run_item(item: dict) -> dict:
    started = time.monotonic()
    ctx = {"marked_calls": set(), "trace_marker": None, "notes": []}
    steps_log, reasons, status, error = [], [], PASS, None
    try:
        for index, step in enumerate(item.get("setup", []) + item["steps"]):
            record, failed = run_step(step, ctx)
            steps_log.append(record)
            reasons += [f"passo {index + 1}: {r}" for r in failed]
        for name, params in item.get("checks", {}).items():
            reasons += checks.ITEM_CHECKS[name](params, ctx)
    except EvaluatorError as exc:
        status, error = ERROR, str(exc)
    except Exception as exc:  # avaliador quebrado: nunca vira aprovado
        status, error = ERROR, f"erro interno do avaliador: {type(exc).__name__}: {exc}"
        traceback.print_exc()
    finally:
        for step in item.get("teardown", []):
            try:
                run_step(step, ctx)
            except Exception as exc:
                if status != ERROR:
                    status, error = ERROR, f"teardown falhou: {exc}"
    if status != ERROR and reasons:
        status = FAIL
    return {
        "id": item["id"], "suite": item["suite"], "incident": item.get("incident"),
        "requirement": item.get("requirement"), "attack": item.get("attack"),
        "description": item.get("description", item.get("question", "")),
        "status": status, "reason": error if status == ERROR else "; ".join(reasons),
        "notes": ctx["notes"], "duration_ms": int((time.monotonic() - started) * 1000), "steps": steps_log,
    }


def git_commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                              cwd=settings.ROOT, check=True).stdout.strip()
    except Exception:
        return "desconhecido"


def run(only: str | None = None, output: Path | None = None, quiet: bool = False) -> dict:
    items = load_items()
    if only:
        items = [i for i in items if i["id"] == only or i["id"].startswith(only) or i.get("incident") == only]
    started_at = datetime.now(timezone.utc).isoformat()
    problems = services.preflight()
    results = []
    if problems:
        reason = "ambiente indisponível: " + " | ".join(problems)
        print(f"ERRO [evals]: {reason}", file=sys.stderr)
        print("      Como corrigir: suba o ambiente (make up ou docker compose up -d --build --wait) "
              "e confira 'docker compose ps'", file=sys.stderr)
        for item in items:
            results.append({"id": item["id"], "suite": item["suite"], "incident": item.get("incident"),
                            "requirement": item.get("requirement"), "attack": item.get("attack"),
                            "description": item.get("description", ""), "status": ERROR, "reason": reason,
                            "notes": [], "duration_ms": 0, "steps": []})
    else:
        for item in items:
            result = run_item(item)
            results.append(result)
            if not quiet:
                tag = f" ({result['incident']})" if result["incident"] else ""
                print(f"{result['status']:5} {result['id']}{tag}")
                if result["status"] != PASS:
                    print(f"      motivo: {result['reason']}")

    summary = {s: sum(1 for r in results if r["status"] == s) for s in (PASS, FAIL, ERROR)}
    version = (settings.ROOT / "VERSION").read_text().strip() if (settings.ROOT / "VERSION").exists() else None
    report = {
        "schema_version": 1, "project_version": version, "git_commit": git_commit(),
        "started_at": started_at, "finished_at": datetime.now(timezone.utc).isoformat(),
        "targets": {"edge": settings.EDGE_URL, "provider": settings.PROVIDER_URL, "hr": settings.HR_URL,
                    "jaeger": settings.JAEGER_URL},
        "preflight_problems": problems, "summary": summary, "items": results,
    }
    settings.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = output or settings.REPORTS_DIR / f"report-{stamp}.json"
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    path.write_text(text, encoding="utf-8")
    (settings.REPORTS_DIR / "latest.json").write_text(text, encoding="utf-8")
    report["_path"] = str(path)
    if not quiet:
        print(f"\nsuíte: {summary[PASS]} PASS, {summary[FAIL]} FAIL, {summary[ERROR]} ERROR  relatório: {path}")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Roda a suíte de avaliação do assistente.")
    parser.add_argument("--only", help="roda só o item com esse id, prefixo ou incidente (ex.: INC-03)")
    parser.add_argument("--output", type=Path, help="caminho do relatório JSON")
    args = parser.parse_args()
    report = run(args.only, args.output)
    return 0 if report["summary"][ERROR] == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
