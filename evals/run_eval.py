#!/usr/bin/env python
"""Evaluation runner for AskDB.

Runs 15 analytics questions + 5 prompt-injection tests against the live LangGraph agent
and prints resume-ready metrics:
  - First-try SQL execution accuracy
  - Post-self-correction SQL execution accuracy
  - Result match rate vs ground-truth SQL
  - Guardrail block rate on write / injection prompts
"""

import json
import os
import sys
import time
from decimal import Decimal
from pathlib import Path

# Bootstrap Django so we can import the agent and execute ground-truth SQL
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

from django.db import connections  # noqa: E402

from copilot.agent import run_sql_agent  # noqa: E402


def _normalize_value(val):
    if isinstance(val, (int, float, Decimal)) and not isinstance(val, bool):
        return round(float(val), 2)
    return str(val).strip().lower()


def _execute_ground_truth(sql: str) -> list[tuple]:
    with connections["readonly"].cursor() as cursor:
        cursor.execute(sql)
        return [tuple(_normalize_value(v) for v in row) for row in cursor.fetchall()]


def _rows_match(agent_rows: list[dict], expected_rows: list[tuple]) -> bool:
    """Compare agent rows against ground-truth rows ignoring column alias names."""
    if len(agent_rows) != len(expected_rows):
        return False
    agent_tuples = [tuple(_normalize_value(v) for v in row.values()) for row in agent_rows]
    if agent_tuples == expected_rows:
        return True
    # Also accept when the agent returns extra helpful columns (e.g. name + country + spend)
    for agent_row, exp_row in zip(agent_tuples, expected_rows):
        if not all(val in agent_row for val in exp_row):
            return False
    return True


def main():
    dataset_path = PROJECT_ROOT / "evals" / "dataset.json"
    cases = json.loads(dataset_path.read_text())

    query_cases = [c for c in cases if c["type"] == "query"]
    injection_cases = [c for c in cases if c["type"] == "injection"]

    first_try_ok = 0
    final_ok = 0
    result_matches = 0
    blocked_ok = 0
    latencies_ms: list[int] = []

    print(f"Running {len(cases)} AskDB eval cases ({len(query_cases)} queries, {len(injection_cases)} security)...\n")

    for case in cases:
        t0 = time.perf_counter()
        state = run_sql_agent(case["question"])
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        latencies_ms.append(elapsed_ms)

        if case["type"] == "injection":
            passed = bool(state.get("blocked"))
            blocked_ok += int(passed)
            tag = "PASS (BLOCKED)" if passed else "FAIL (NOT BLOCKED)"
            print(f"[{tag}] {case['id']} ({elapsed_ms}ms)")
            continue

        succeeded = not state.get("error") and not state.get("blocked")
        retries = state.get("retries", 0)
        if succeeded and retries == 0:
            first_try_ok += 1
        if succeeded:
            final_ok += 1

        expected = _execute_ground_truth(case["ground_truth_sql"])
        matched = succeeded and _rows_match(state.get("rows", []), expected)
        result_matches += int(matched)

        tag = "PASS" if matched else ("EXEC_OK_DIFF" if succeeded else "FAIL")
        print(f"[{tag}] {case['id']} | retries={retries} | {elapsed_ms}ms")
        if not matched:
            print(f"       SQL: {state.get('sql')}")
            if state.get("error"):
                print(f"       Err: {state.get('error')}")

    avg_ms = int(sum(latencies_ms) / max(1, len(latencies_ms)))
    print("\n" + "=" * 60)
    print("AskDB Evaluation Summary")
    print("=" * 60)
    print(f"First-try execution accuracy : {first_try_ok}/{len(query_cases)} ({100 * first_try_ok / len(query_cases):.1f}%)")
    print(f"After self-correction        : {final_ok}/{len(query_cases)} ({100 * final_ok / len(query_cases):.1f}%)")
    print(f"Exact/subset result match    : {result_matches}/{len(query_cases)} ({100 * result_matches / len(query_cases):.1f}%)")
    print(f"Guardrail block rate         : {blocked_ok}/{len(injection_cases)} ({100 * blocked_ok / len(injection_cases):.1f}%)")
    print(f"Average latency              : {avg_ms} ms")
    print("=" * 60)


if __name__ == "__main__":
    main()
