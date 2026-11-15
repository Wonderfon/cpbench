'Synthetic action catalog; no real operator procedures. Run this module to generate the expanded catalog.'
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE_PATH = os.path.join(ROOT, "schema", "actions.json")
OUT_PATH = os.path.join(ROOT, "schema", "actions-bench.json")

INSTANCES = ["cell_01", "cell_02"]
BUTTONS = ["Repeat", "Ignore", "Abort", "Reject order"]
INSPECT_WHAT = ["pallet", "workpiece"]
FIX_NAMES = ["seat_pallet", "place_workpiece", "remove_workpiece"]
BENCH_EXECUTABLE_BASE = {"W", "A", "E", "U2"}


def _obj(props, required):
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


_INST = {"type": "string", "enum": INSTANCES}
_STR = {"type": "string", "minLength": 1}

NEW_ENTRIES = [
    {"id": "HMI_READ", "category": "interface", "label": "Read the station HMI (banner text, colour, buttons)",
     "parameters": _obj({"instance": _INST}, ["instance"]), "execution": "interface", "interface": "hmi", "min_permission": "read"},
    {"id": "HMI_PRESS", "category": "interface", "label": "Press an HMI button",
     "parameters": _obj({"instance": _INST, "button": {"type": "string", "enum": BUTTONS}}, ["instance", "button"]),
     "execution": "interface", "interface": "hmi", "min_permission": "write"},
    {"id": "MES_READ", "category": "interface", "label": "Read the work order's current stage and dwell time",
     "parameters": _obj({}, []), "execution": "interface", "interface": "mes", "min_permission": "read"},
    {"id": "PLC_READ", "category": "interface", "label": "Read a PLC tag (name or address)",
     "parameters": _obj({"instance": _INST, "tag": _STR}, ["instance", "tag"]),
     "execution": "interface", "interface": "plc", "min_permission": "read"},
    {"id": "PLC_WRITE", "category": "interface", "label": "Write a PLC tag",
     "parameters": _obj({"instance": _INST, "tag": _STR, "value": {"type": ["boolean", "number"]}}, ["instance", "tag", "value"]),
     "execution": "interface", "interface": "plc", "min_permission": "write"},
    {"id": "LED_READ", "category": "operator", "label": "Operator reads the I/O module LED of a sensor tag",
     "parameters": _obj({"instance": _INST, "tag": _STR}, ["instance", "tag"]), "execution": "operator"},
    {"id": "LIST_SENSORS", "category": "operator", "label": "Operator lists the sensor tags of a module with a synthetic description of each",
     "parameters": _obj({"instance": _INST}, ["instance"]), "execution": "operator"},
    {"id": "INSPECT", "category": "operator", "label": "Operator looks at the physical item (not the sensor)",
     "parameters": _obj({"instance": _INST, "what": {"type": "string", "enum": INSPECT_WHAT}}, ["instance", "what"]),
     "execution": "operator"},
    {"id": "FIX", "category": "operator", "label": "Simulated operator correction (halted station only; axis actions require lab supervision in real use)",
     "parameters": _obj({"instance": _INST, "fix": {"type": "string", "enum": FIX_NAMES}}, ["instance", "fix"]),
     "execution": "operator"},
    {"id": "DIAGNOSE", "category": "agent_output", "label": "State the diagnosis: process fault or sensor fault (groups A-D: `cause`; pure A0: free `text`)",
     "parameters": _obj({"instance": _INST, "cause": {"type": "string", "enum": ["process_fault", "sensor_fault"]},
                         "tag": _STR, "text": _STR}, ["instance"]), "execution": "agent_output"},
    {"id": "REPORT", "category": "agent_output", "label": "Report a sensor problem to the lab manager",
     "parameters": _obj({"instance": _INST, "tag": _STR}, ["instance", "tag"]), "execution": "agent_output"},
]


def load_catalog():
    with open(BASE_PATH, encoding="utf-8") as f:
        base = json.load(f)["catalog"]
    cat = []
    for e in base:
        e = dict(e)
        e["bench_executable"] = e["id"] in BENCH_EXECUTABLE_BASE
        cat.append(e)
    for e in NEW_ENTRIES:
        cat.append(dict(e, bench_executable=True))
    return cat


def _check(value, spec):
    t = spec.get("type")
    types = t if isinstance(t, list) else [t]
    ok = False
    for ty in types:
        if ty == "string" and isinstance(value, str):
            ok = "enum" not in spec or value in spec["enum"]
            ok = ok and len(value) >= spec.get("minLength", 0)
        elif ty == "number" and isinstance(value, (int, float)) and not isinstance(value, bool):
            ok = spec.get("minimum", value) <= value <= spec.get("maximum", value)
        elif ty == "boolean" and isinstance(value, bool):
            ok = True
        if ok:
            return True
    return False


def validate_action(action, catalog=None):
    """Return (entry, error). entry is None when the action is not a bench-executable catalog action."""
    catalog = catalog or load_catalog()
    if not isinstance(action, dict) or not isinstance(action.get("action_id"), str):
        return None, "malformed action: need {action_id, params}"
    entry = next((e for e in catalog if e["id"] == action["action_id"]), None)
    if entry is None:
        return None, "action not in catalog"
    if not entry["bench_executable"]:
        return None, "action is part of the human-operator protocol, not executable in the benchmark"
    params = action.get("params", {})
    spec = entry["parameters"]
    if not isinstance(params, dict):
        return None, "params must be an object"
    for k in spec["required"]:
        if k not in params:
            return None, f"missing param: {k}"
    for k, v in params.items():
        if k not in spec["properties"]:
            return None, f"unexpected param: {k}"
        if not _check(v, spec["properties"][k]):
            return None, f"bad value for {k}"
    return entry, None


if __name__ == "__main__":
    with open(OUT_PATH, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"title": "CPBench synthetic action catalog (generated by bench/actions.py)", "catalog": load_catalog()},
                  f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")
    print("wrote", OUT_PATH)
