"""Synthetic evidence only. No hardware or human-study validation is claimed."""
TIERS = ("verified", "pending", "unverified")


def apply_evidence(question):
    question["ground_truth"] = "unverified"
    question["branch_evidence"] = {
        b: {"status": "synthetic_only", "source_files": [], "scope": "fictional smoke-test fixture"}
        for b in ("real_alarm", "sensor_false_alarm")
    }
    question["source_files"] = []
    question["validation_source_files"] = []
    return question
