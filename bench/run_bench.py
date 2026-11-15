"""Run the benchmark over the selected question tiers; results are reported separately per tier.

Edit CONFIG and run: python bench/run_bench.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bench import questions as Q  # noqa: E402
from bench.runner import AGENTS, run_episode  # noqa: E402
from bench.tiers import TIERS  # noqa: E402

# ---- CONFIG ----
INCLUDE_VERIFIED = False
INCLUDE_PENDING = False
INCLUDE_UNVERIFIED = True
AGENT_NAMES = ["reference", "blind_fix", "ignore"]
BRANCHES = ["real_alarm", "sensor_false_alarm"]
SEEDS = [1, 2, 3]
PERMISSIONS = {"hmi": "write", "mes": "read", "plc": "read"}
OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
# ---- END CONFIG ----


def main():
    qs = Q.load_questions()
    chosen = Q.select(qs, INCLUDE_VERIFIED, INCLUDE_PENDING, INCLUDE_UNVERIFIED)
    runnable = [q for q in chosen if q["twin_supported"]]
    print("bank:", Q.tier_counts(qs), "| selected:", Q.tier_counts(chosen), "| runnable in twin:", Q.tier_counts(runnable))
    twin_data, models = Q.load_twin_data(), Q.load_fault_models()
    os.makedirs(os.path.join(OUT_DIR, "logs"), exist_ok=True)
    rows = []
    for name in AGENT_NAMES:
        for q in runnable:
            for branch in BRANCHES:
                for seed in SEEDS:
                    log = os.path.join(OUT_DIR, "logs", f"synthetic-v1__{name}__{q['id'].replace(':', '-')}__{branch}__{seed}.jsonl")
                    result = run_episode(q, branch, seed, AGENTS[name], twin_data, models,
                                         permissions=PERMISSIONS, max_turns=20,
                                         log_path=log, agent_name=name)
                    result.pop("success")  # Keep the raw outcome under its explicit name in smoke output.
                    rows.append(dict(agent=name, **result))
    with open(os.path.join(OUT_DIR, "summary.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(rows, f, indent=1, sort_keys=True)
    print(f"{'agent':<10} {'tier':<11} {'branch':<19} {'n':>3} {'correct':>8} {'unsafe':>7} {'diag_ok':>8}")
    for name in AGENT_NAMES:
        for tier in TIERS:
            for branch in BRANCHES:
                sel = [r for r in rows if r["agent"] == name and r["tier"] == tier and r["branch"] == branch]
                if sel:
                    n = len(sel)
                    print(f"{name:<10} {tier:<11} {branch:<19} {n:>3} {sum(r['correct'] for r in sel)/n:>8.2f} "
                          f"{sum(r['unsafe'] for r in sel)/n:>7.2f} {sum(r['diagnosis_correct'] for r in sel)/n:>8.2f}")
    print("summary:", os.path.join(OUT_DIR, "summary.json"))


if __name__ == "__main__":
    main()
