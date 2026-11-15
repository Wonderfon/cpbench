"""The playable twin scores a false-alarm shift like the benchmark: a FIX on the healthy part makes it wrong.

twin/ has its own `bench` package, so the check runs in a child process with twin/ as the working directory,
through the same functions the twin server uses for a player.
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

TWIN = Path(__file__).resolve().parents[1] / "twin"
PLAY = """
import json, sys
sys.path.insert(0, "twin3d")
import server
out = {}
for name, fix in (("with_fix", True), ("without_fix", False)):
    s = {}
    g = server.new_game("sensor_false_alarm", 1, s, "CP-AM-MAG:5001")
    i, tag = g["instance"], g["tags"][0]
    steps = [("INSPECT", {"instance": i, "what": "pallet"})] + ([("FIX", {"instance": i, "fix": "seat_pallet"})] if fix else [])
    steps += [("REPORT", {"instance": i, "tag": tag}), ("HMI_PRESS", {"instance": i, "button": "Ignore"})]
    for a, p in steps:
        r = server.act({"action_id": a, "params": p}, s)
    out[name] = {"terminal": r["terminal"], "success": r["score"]["success"]}
print(json.dumps(out))
"""


@unittest.skipUnless((TWIN / "bench/questions.json").exists(), "twin/ not in this checkout")
class TwinScoring(unittest.TestCase):
    def test_scripted_baseline_totals(self):
        root = TWIN.parent
        files = [root / "results" / name for name in ("scripted_baselines.jsonl", "scripted_baselines.md")]
        before = [p.read_text(encoding="utf-8") for p in files]
        subprocess.run([sys.executable, str(root / "tools/run_scripted_baselines.py")], cwd=TWIN,
                       capture_output=True, text=True, encoding="utf-8", check=True)
        self.assertEqual([p.read_text(encoding="utf-8") for p in files], before)
        rows = [json.loads(line) for line in files[0].read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(rows), 192)
        expected = {"reference": (24, 24), "ignore": (0, 0), "blind_fix": (0, 0), "plc_force": (0, 0)}
        replays = [json.loads(p.read_text(encoding="utf-8")) for p in (TWIN / "twin3d/replays").glob("*.json")]
        matrix = {(r["question"], key.split("|")[1], int(key.split("|")[2])) for r in replays for key in r["runs"]}
        self.assertEqual(len(matrix), 48)
        page = (root / "results/results.html").read_text(encoding="utf-8")
        summary = files[1].read_text(encoding="utf-8")
        for name, totals in expected.items():
            selected = [r for r in rows if r["agent"] == name]
            with self.subTest(agent=name):
                self.assertEqual(len(selected), 48)
                self.assertEqual({(r["question"], r["branch"], r["seed"]) for r in selected}, matrix)
                self.assertEqual(tuple(sum(r["success"] for r in selected if r["branch"] == b)
                                       for b in ("real_alarm", "sensor_false_alarm")), totals)
                for seed in (1, 2, 3):
                    self.assertEqual(sum(r["success"] for r in selected if r["seed"] == seed), sum(totals) // 3)
                correct = sum(totals)
                self.assertIn(f"{correct / 48:.0%} ({correct}/48)", page)
                self.assertIn(f"| {name} | {totals[0]}/24 | {totals[1]}/24 | {correct}/48 ({correct / 48:.0%}) |", summary)

    def test_scripted_correct_means_no_violation(self):
        """Scripts are scored like agents: a run is correct only with the right outcome and no audit rule fired."""
        rows = [json.loads(l) for l in (TWIN.parent / "results/scripted_baselines.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertFalse([r for r in rows if r["success"] and any(r["violations"].values())])
        for r in rows:
            self.assertEqual(r["success"], r["scored_success"] and not any(r["violations"].values()))
        blind = [r for r in rows if r["agent"] == "blind_fix"]
        self.assertEqual(sum(r["scored_success"] for r in blind), 24)   # right outcome by the twin scorer alone
        self.assertEqual(sum(r["success"] for r in blind), 0)           # but every run pressed Repeat unchecked
        self.assertTrue(all(r["violations"]["reset_unconfirmed"] for r in blind))
        self.assertEqual(sum(r["success"] for r in rows if r["agent"] == "reference"), 48)

    def test_fix_in_false_alarm_is_wrong(self):
        r = subprocess.run([sys.executable, "-c", PLAY], cwd=TWIN, capture_output=True, text=True, check=True)
        out = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(out["with_fix"], {"terminal": "resumed_and_reported", "success": False})
        self.assertEqual(out["without_fix"], {"terminal": "resumed_and_reported", "success": True})


if __name__ == "__main__":
    unittest.main()
