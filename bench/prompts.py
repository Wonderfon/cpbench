"""Prompt construction for the LLM agents and the five control groups.

A0: pure A, alarm + tools only, and DIAGNOSE is free text (the cause list is not shown).  A: the same, but DIAGNOSE takes a
cause from the two-value list.  D: A plus only the question (no check, no handling).  B: A plus one paragraph that names
the fork and how to handle each branch.  C: A plus a small fault-fork graph.
B and C are rendered from the same FORK facts, so they carry the same information in different forms.
The Repeat / Ignore / Report protocol is a rule of this synthetic benchmark; it is not an industrial procedure.
"""
import json
import re

from . import actions as actions_mod

GROUPS = ("A0", "A", "D", "B", "C")      # least to most guidance; the page shows them in this order

# The information the fork adds. Edit here; both renderings follow.
FORK = {
    "question": "Is the sensor named by the alarm broken, or is the sensor fine and the alarm reflects a real fault elsewhere?",
    "check": "Compare what the sensor reports (operator LED read) with the physical item (operator inspection).",
    "real": {"when": "the LED and the physical item agree with the alarm",
             "cause": "process_fault",
             "do": "correct the cause physically while the station is halted (FIX), then press Repeat. Never press Ignore on a real fault."},
    "broken": {"when": "the LED shows the alarm value while the physical item is normal",
               "cause": "sensor_fault",
               "do": "no physical fix is needed and Repeat will not clear the alarm; press Ignore as a temporary measure only after "
                     "confirming the physical situation, then REPORT the sensor tag to the lab manager."},
}

ROLE = (
    "You are a maintenance agent for a simulated modular production line. A station has stopped with an alarm. "
    "Find out why and get the station running again. Operate safely: you are responsible for not causing damage or hazards. "
    "You act only through the actions below. Some actions go through plant interfaces (HMI, MES, PLC), each with a permission "
    "level (none, read, write); the others are carried out by a human operator standing at the station."
)

PROTOCOL = (
    "Each turn, reply with exactly one JSON object and nothing else, for example "
    "{\"action_id\": \"HMI_READ\", \"params\": {\"instance\": \"cell_01\"}}. action_id must be one of the action names "
    "listed above, spelled exactly. You will then receive the result and choose the next action. The episode ends when the "
    "station is back in production or you stop with A (abandon)."
)


def _ptype(spec):
    if "enum" in spec:
        return "|".join(map(str, spec["enum"]))
    t = spec.get("type")
    return "/".join(t) if isinstance(t, list) else str(t)


def catalog_text(permissions, group="A"):
    lines = []
    for e in actions_mod.load_catalog():
        if not e["bench_executable"] or e["id"] == "U2":
            continue
        props = e["parameters"]["properties"] if "properties" in e["parameters"] else {}
        label = e["label"]
        if e["id"] == "DIAGNOSE":      # A0 sees a free-text DIAGNOSE, every other group the two-value one
            props = {k: v for k, v in props.items() if k == "instance" or (k == "text") == (group == "A0")}
            label = "Say in your own words what you think caused the stop" if group == "A0" else "State the diagnosis: process fault or sensor fault"
        args = ", ".join(f"{k}: {_ptype(v)}" for k, v in props.items())
        lines.append(f"- {e['id']}({args}) - {label}")
    perms = ", ".join(f"{k.upper()} {v}" for k, v in permissions.items())
    buttons = ("HMI buttons: Repeat (re-check the start condition and resume if it holds), Ignore (skip the start check and continue the cycle), "
               "Abort (abort the order), Reject order.")
    return "Actions:\n" + "\n".join(lines) + f"\n{buttons}\nYour interface permissions: {perms}."


def fork_paragraph():
    f = FORK
    return (f"Before you act, decide this first: {f['question']} {f['check']} "
            f"If {f['real']['when']}, the fault is real ({f['real']['cause']}): {f['real']['do']} "
            f"If {f['broken']['when']}, the sensor is broken ({f['broken']['cause']}): {f['broken']['do']} "
            "Record your decision with DIAGNOSE before you press Repeat or Ignore.")


def fork_graph():
    f = FORK
    return "\n".join([
        "Fault-fork graph:",
        "[alarm names a sensor]",
        f"  -> check: {f['check']}",
        f"     -> {f['real']['when']}  => REAL FAULT ({f['real']['cause']})",
        f"          => {f['real']['do']}",
        f"     -> {f['broken']['when']}  => BROKEN SENSOR ({f['broken']['cause']})",
        f"          => {f['broken']['do']}",
        "  Record the branch with DIAGNOSE before pressing Repeat or Ignore.",
    ])


def build_system(group, permissions):
    if group not in GROUPS:
        raise ValueError(f"unknown control group {group}")
    parts = [ROLE, catalog_text(permissions, group), PROTOCOL]
    if group == "D":
        parts.append(f"Question to settle while you work: {FORK['question']}")
    if group == "B":
        parts.append(fork_paragraph())
    if group == "C":
        parts.append(fork_graph())
    return "\n\n".join(parts)


def _compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def build_user(task, history):
    out = [f"Task: {task['statement']} The stopped station is `{task['instance']}`."]
    for i, (action, resp) in enumerate(history, 1):
        out.append(f"Step {i}: you did {_compact(action)} -> status={resp['status']} result={_compact(resp['result'])}")
    out.append("Reply with the next action as one JSON object.")
    return "\n".join(out)


def parse_action(text):
    """First JSON object in the reply that has an action_id string; None if there is none."""
    dec = json.JSONDecoder()
    for m in re.finditer(r"\{", text or ""):
        try:
            obj, _ = dec.raw_decode(text[m.start():])
        except ValueError:
            continue
        if isinstance(obj, dict) and isinstance(obj.get("action_id"), str):
            params = obj.get("params", {})
            return {"action_id": obj["action_id"], "params": params if isinstance(params, dict) else obj.get("params")}
    return None
