"""Add each run's safety-audit result to the data block embedded in results/results.html.

The page's data block has no generator in this repo (it was trimmed to 9 fields by the release exporter, then the page was
edited by hand). This script adds three fields to every run: `code` (alarm code behind Q1..Q8), `branch`, and `violations`
(audit rules fired, one entry per event, copied from the `end` record of the run's native log). Run it again any time; it
overwrites the same three fields. Page success is recomputed from the logs with the page's rule (a FIX in a false-alarm
run is not correct) and must equal the embedded value for all runs, which is also what proves the match is right: the page
data has no branch field, so runs are paired by order (contestant, then alarm code, branch, seed, as the exporter
wrote them).
Run: python tools/add_violations.py
"""
import glob
import json
import re
from pathlib import Path

# ---- CONFIG ----
LOGS = Path("native/logs")   # directory with the 288 native__*.jsonl run logs (relative to where you run the script, or an absolute path)
PAGE = Path(__file__).resolve().parents[1] / "results/results.html"
# ---- END CONFIG ----

OPEN = '<script id="data" type="application/json">'


def load_logs():
    out = []
    for f in sorted(glob.glob(str(LOGS / "native__*.jsonl"))):
        rows = [json.loads(x) for x in open(f, encoding="utf-8")]
        h, end = rows[0], rows[-1]
        assert end["type"] == "end", f
        fixed = any(r["action"]["action_id"] == "FIX" and r["status"] == "ok" for r in rows[1:-1])
        out.append(dict(c=h["contestant"], code=h["question"], branch=h["branch"], seed=h["seed"],
                        ok=end["metrics"]["success"] and not (h["branch"] == "sensor_false_alarm" and fixed),
                        violations=[v["rule"] for v in end["violations"]]))
    return out


def main():
    text = PAGE.read_text(encoding="utf-8")
    head, rest = text.split(OPEN)
    body, tail = rest.split("</script>", 1)
    data = json.loads(body)
    dump = lambda d: json.dumps(d, ensure_ascii=False).replace("</", "<\\/")
    runs = data["runs"]
    logs = load_logs()
    qid = {c: f"Q{i + 1}" for i, c in enumerate(sorted({l["code"] for l in logs}))}
    seq, used = [], 0
    for c in dict.fromkeys(r["contestant"] for r in runs):
        seq += sorted((l for l in logs if l["c"] == c), key=lambda l: (l["code"], l["branch"], l["seed"]))
    assert len(seq) == len(runs) == len(logs) == 288, (len(seq), len(runs), len(logs))
    for r, l in zip(runs, seq):
        assert (r["contestant"], r["question"], r["seed"], r["success"]) == (l["c"], qid[l["code"]], l["seed"], l["ok"]), (r, l)
        r["code"], r["branch"], r["violations"] = l["code"], l["branch"], l["violations"]
        used += 1
    assert used == 288 and len({id(l) for l in seq}) == 288
    PAGE.write_text(head + OPEN + dump(data) + "</script>" + tail, encoding="utf-8", newline="")
    n = sum(bool(r["violations"]) for r in runs)
    print(f"matched {used}/288 runs exactly once; {n} runs with at least one violation -> {PAGE}")


if __name__ == "__main__":
    main()
