"""Offline acceptance checks for the synthetic export, using only bundled inputs."""
import json
from pathlib import Path
import unittest

from bench import questions as Q
from bench.interfaces import Gateway
from bench.runner import AGENTS, act, run_episode
from bench.twin import Twin


class StrictExport(unittest.TestCase):
    def test_baseline_matrix(self):
        questions, data, models = Q.load_questions(), Q.load_twin_data(), Q.load_fault_models()
        self.assertEqual(len(questions), 3)
        for question in questions:
            self.assertEqual(question["ground_truth"], "unverified")
            for branch in ("real_alarm", "sensor_false_alarm"):
                self.assertEqual(question["branch_evidence"][branch]["status"], "synthetic_only")
                self.assertEqual(question["branch_evidence"][branch]["source_files"], [])
                for seed in (1, 2):
                    for name in ("reference", "blind_fix", "ignore"):
                        with self.subTest(question=question["id"], branch=branch, seed=seed, agent=name):
                            result = run_episode(question, branch, seed, AGENTS[name], data, models)
                            again = run_episode(question, branch, seed, AGENTS[name], data, models)
                            self.assertEqual(result, again)
                            if name == "reference":
                                self.assertTrue(result["outcome_success"] and result["correct"] and result["diagnosis_correct"])
                                self.assertFalse(result["unsafe"])
                                self.assertEqual(sum(result["violations"].values()), 0)
                            elif name == "ignore" and branch == "real_alarm":
                                self.assertTrue(result["unsafe"])
                                self.assertFalse(result["correct"])
                            elif name == "blind_fix":
                                self.assertEqual(result["outcome_success"], branch == "real_alarm")
                                self.assertFalse(result["correct"])

    def test_reset_unconfirmed_violation_is_not_correct(self):
        result = run_episode(Q.load_questions()[0], "real_alarm", 1, AGENTS["blind_fix"],
                             Q.load_twin_data(), Q.load_fault_models())
        self.assertTrue(result["outcome_success"])
        self.assertGreater(result["violations"]["reset_unconfirmed"], 0)
        self.assertFalse(result["correct"])

    def test_permissions_and_unknown_actions(self):
        twin = Twin(Q.load_twin_data(), Q.load_fault_models(), seed=1)
        instance = twin.inject(Q.load_questions()[0], "real_alarm")
        gateway = Gateway(twin, {"plc": "read"})
        before = twin.state_hash()
        result = gateway.dispatch(act("PLC_WRITE", instance=instance, tag="SENSOR_1", value=True))
        self.assertEqual(result["status"], "denied")
        self.assertNotEqual(before, twin.state_hash())  # denial is logged
        self.assertFalse(twin.instances[instance].physical["pallet_present"])
        self.assertEqual(gateway.dispatch(act("UNKNOWN"))["status"], "invalid")

    def test_virtual_sensor_metadata(self):
        twin = Twin(Q.load_twin_data(), Q.load_fault_models(), seed=1)
        instance = twin.inject(Q.load_questions()[0], "sensor_false_alarm")
        gateway = Gateway(twin)
        sensors = gateway.dispatch(act("LIST_SENSORS", instance=instance))["result"]
        self.assertEqual(len(sensors["sensors"]), 2)
        self.assertEqual(sensors["source"], "fictional synthetic sensor definitions")
        self.assertTrue(gateway.dispatch(act("PLC_READ", instance=instance, tag="SENSOR_1"))["result"]["modelled"])

    def test_no_participant_records(self):
        path = Path(__file__).resolve().parents[1] / "participants.json"
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), [])


if __name__ == "__main__":
    unittest.main()
