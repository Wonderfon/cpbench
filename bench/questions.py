"""Question bank loading and tier selection."""
import json
import os
import re

from .tiers import TIERS, apply_evidence

HERE = os.path.dirname(os.path.abspath(__file__))
QUESTIONS_PATH = os.path.join(HERE, "questions.json")
TWIN_DATA_PATH = os.path.join(HERE, "twin_data.json")
FAULT_MODELS_PATH = os.path.join(HERE, "fault_models.json")


def _load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_questions(path=QUESTIONS_PATH):
    qs = _load(path)["questions"]
    for q in qs:
        apply_evidence(q)
    return qs


def load_twin_data(path=TWIN_DATA_PATH):
    return _load(path)


def load_fault_models(path=FAULT_MODELS_PATH):
    return _load(path)


def select(questions, verified=True, pending=True, unverified=False, twin_only=False):
    """The three tier checkboxes of the run configuration."""
    on = {"verified": verified, "pending": pending, "unverified": unverified}
    return [q for q in questions if on[q["ground_truth"]] and (q["twin_supported"] or not twin_only)]


def hint_conflict(question, fault_models):
    """Where the synthetic HMI hint disagrees with the synthetic sensor definition: 'wrong_hint' (hint names another tag),
    'no_hint' (no sensor tag in the hint), or None. Only questions with a twin fault model can conflict."""
    model = fault_models["models"].get(question["id"])
    if model is None:
        return None
    m = re.search(r"SENSOR_\d+", question.get("hmi_hint") or "")
    return None if m and m.group(0) == model["tag"] else ("wrong_hint" if m else "no_hint")


def hinted_tag(question):
    m = re.search(r"SENSOR_\d+", question.get("hmi_hint") or "")
    return m.group(0) if m else None


def tier_counts(questions):
    return {t: sum(1 for q in questions if q["ground_truth"] == t) for t in TIERS}
