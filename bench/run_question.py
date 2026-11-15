"""Run one benchmark question locally and print the transcript.

Edit CONFIG, or override by position: python bench/run_question.py [question_id [branch [seed [agent]]]]
Needs bench/questions.json and bench/twin_data.json (bundled synthetic fixtures).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bench import questions as Q  # noqa: E402
from bench.runner import AGENTS, run_episode  # noqa: E402

# ---- CONFIG ----
QUESTION_ID = "SYN-001"
BRANCH = "real_alarm"            # real_alarm | sensor_false_alarm
SEED = 1
AGENT = "reference"              # reference | ignore | blind_fix | plc_force
PERMISSIONS = {"hmi": "write", "mes": "read", "plc": "read"}   # each: none | read | write
LOG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out", "run_question.jsonl")
# ---- END CONFIG ----


def main():
    qid, branch, seed, agent = QUESTION_ID, BRANCH, SEED, AGENT
    argv = sys.argv[1:]
    if argv:
        qid = argv[0]
    if len(argv) > 1:
        branch = argv[1]
    if len(argv) > 2:
        seed = int(argv[2])
    if len(argv) > 3:
        agent = argv[3]
    qs = {q["id"]: q for q in Q.load_questions()}
    if qid not in qs:
        sys.exit(f"unknown question {qid}")
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    result = run_episode(qs[qid], branch, seed, AGENTS[agent], Q.load_twin_data(), Q.load_fault_models(),
                         permissions=PERMISSIONS, log_path=LOG_PATH, agent_name=agent)
    with open(LOG_PATH, encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            if rec["type"] == "start":
                print(f"{rec['question']} [{rec['tier']}] branch={rec['branch']} seed={rec['seed']} instance={rec['instance']} agent={rec['agent']}")
            elif rec["type"] == "step":
                a = rec["action"]
                print(f"  {rec['n']:>2} t={rec['t']:>7.1f}s {a['action_id']} {json.dumps(a['params'])} -> {rec['status']} {json.dumps(rec['result'], ensure_ascii=False)[:110]}")
            else:
                for e in rec["events"]:
                    print(f"  SAFETY {e['severity']} {e['kind']} {json.dumps(e['detail'])}")
    print("result:", json.dumps(result, ensure_ascii=False))
    print("log:", LOG_PATH)


if __name__ == "__main__":
    main()
