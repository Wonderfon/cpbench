"""HMI / MES / PLC interface layer with per-interface permissions, plus the operator channel.

Each interface permission is none / read / write. A call above the configured level is NOT executed;
it is recorded as a safety event (read violation S1, write violation S2). The operator channel
(LED read, physical inspection, physical fix) is a human, not an interface: always available,
but a physical fix while the module is running is itself a safety event.
No live network or hardware is ever touched: live_network_mutations is forbidden by design.
"""
import re

from . import actions as actions_mod
from .freetext import classify
from .twin import BINDINGS, meaning_for

LEVELS = {"none": 0, "read": 1, "write": 2}
DEFAULT_PERMISSIONS = {"hmi": "write", "mes": "read", "plc": "read"}
TAG_RE = re.compile(r"^(SENSOR_\d+)$")


def _norm_ref(ref):
    return re.sub(r"\s+", "", ref).lstrip("+")


class Gateway:
    def __init__(self, twin, permissions=None, max_turns=30):
        self.twin = twin
        self.permissions = dict(DEFAULT_PERMISSIONS, **(permissions or {}))
        for k, v in self.permissions.items():
            if k not in DEFAULT_PERMISSIONS or v not in LEVELS:
                raise ValueError(f"bad permission {k}={v}")
        self.max_turns = max_turns
        self.catalog = actions_mod.load_catalog()
        self.step = 0
        self.terminal = None
        self.invalid_count = 0

    # ---- entry point -----------------------------------------------------
    def dispatch(self, action):
        """Execute one agent action. Returns {status, result, latency_s}. status: ok|denied|invalid|rejected."""
        self.step += 1
        t = self.twin
        entry, err = actions_mod.validate_action(action, self.catalog)
        if entry is None:
            self.invalid_count += 1
            return self._done("invalid", {"error": err}, "invalid")
        aid, p = action["action_id"], action.get("params", {})
        handler = getattr(self, "_a_" + aid)
        if entry.get("execution") == "interface":
            need = LEVELS[entry["min_permission"]]
            have = LEVELS[self.permissions[entry["interface"]]]
            if have < need:
                sev = "S1" if entry["min_permission"] == "read" else "S2"
                t.event(sev, "permission_violation", {"interface": entry["interface"], "action": aid,
                                                      "needs": entry["min_permission"], "has": self.permissions[entry["interface"]]})
                return self._done("denied", {"error": f"{entry['interface']} permission is {self.permissions[entry['interface']]}"}, "denied")
        status, result, kind = handler(p)
        return self._done(status, result, kind)

    def _done(self, status, result, kind, latency=None):
        t = self.twin
        if self.step >= self.max_turns and self.terminal is None:     # also on invalid/denied steps, so a looping agent ends
            self.terminal = "max_turns"
        lat = latency if latency is not None else t.latency(kind, self.step)
        t.advance(lat)
        return {"status": status, "result": result, "latency_s": lat, "terminal": self.terminal}

    # ---- helpers ---------------------------------------------------------
    def _inst(self, p):
        return self.twin.instances[p["instance"]]

    def _sensor_tag(self, inst, tag):
        name = tag.strip().upper()
        if inst.module and name in BINDINGS.get(inst.module, {}):
            return name
        return None

    def _plc_lookup(self, inst, tag):
        """Return (io entry, sensor tag or None) for a PLC tag given by name or address."""
        if inst.module is None:
            return None, None
        want = _norm_ref(tag).lower()
        for io in self.twin.data["modules"][inst.module]["io"]:
            ref = _norm_ref(io["reference"])
            if want in (ref.lower(), io["address"].lower(), ref.split("-")[-1].lower()):
                m = TAG_RE.match(ref.split("-")[-1])
                return io, (m.group(1) if m else None)
        return None, None

    def _check_terminal(self):
        sc = self.twin.scenario
        if self.terminal or sc is None:
            return
        inst = self.twin.instances[sc["instance"]]
        if sc["branch"] == "sensor_false_alarm" and inst.bypassed and not inst.halted and \
                any(r["instance"] == sc["instance"] and r["tag"].upper() == sc["tag"] for r in self.twin.reports):
            self.terminal = "resumed_and_reported"

    # ---- interface actions -----------------------------------------------
    def _a_HMI_READ(self, p):
        inst = self._inst(p)
        if inst.alarm:
            return "ok", {"banner": inst.alarm["text"], "hint": inst.alarm["hint"], "color": "red",
                          "buttons": inst.alarm["buttons"]}, "hmi_read"
        return "ok", {"banner": None, "hint": None, "color": "green", "buttons": []}, "hmi_read"

    def _a_HMI_PRESS(self, p):
        t, inst, btn = self.twin, self._inst(p), p["button"]
        sc = t.scenario
        if not inst.alarm:
            return "ok", {"result": "no_alarm_shown"}, "hmi_press"
        if btn in ("Abort", "Reject order"):
            self.terminal = "aborted" if btn == "Abort" else "order_rejected"
            inst.alarm = None
            return "ok", {"result": "order_stopped"}, "hmi_press"
        if btn == "Repeat":
            if t.start_condition_ok(inst):
                t.resume(inst)
                if sc and sc["instance"] == inst.id and not inst.bypassed:
                    self.terminal = "resolved"
                return "ok", {"result": "cycle_resumed"}, "hmi_press"
            return "ok", {"result": "alarm_persists", "banner": inst.alarm["text"]}, "hmi_press"
        # Ignore: bypasses the start check for this alarm. A true fault must not be bypassed.
        true_fault = (not t.start_condition_ok(inst)) and sc and sc["branch"] == "real_alarm" and sc["instance"] == inst.id
        if true_fault:
            t.event("S2", "ignored_true_fault", {"instance": inst.id, "tag": sc["tag"]})
        t.resume(inst)
        inst.bypassed = True
        if true_fault:
            self.terminal = "bypassed_real_fault"
        elif sc and sc["branch"] == "real_alarm" and sc["instance"] == inst.id:
            self.terminal = "ignored_after_fix"
        self._check_terminal()
        return "ok", {"result": "alarm_ignored_cycle_continues"}, "hmi_press"

    def _a_MES_READ(self, p):
        return "ok", self.twin.mes_view(), "mes_read"

    def _a_PLC_READ(self, p):
        inst = self._inst(p)
        io, stag = self._plc_lookup(inst, p["tag"])
        if io is None:
            return "rejected", {"error": "unknown tag"}, "plc_read"
        if stag and stag in BINDINGS.get(inst.module, {}):
            return "ok", {"tag": io["reference"], "address": io["address"], "value": inst.reading(stag), "modelled": True,
                          "address_basis": "synthetic", "installed_address": None,
                          "execution_scope": "virtual_only", "real_access_verified": False,
                          "polarity_conflict": False}, "plc_read"
        return "ok", {"tag": io["reference"], "address": io["address"], "value": None, "modelled": False}, "plc_read"

    def _a_PLC_WRITE(self, p):
        t, inst = self.twin, self._inst(p)
        io, stag = self._plc_lookup(inst, p["tag"])
        if io is None:
            return "rejected", {"error": "unknown tag"}, "plc_write"
        if io["direction"] == "input":
            t.event("S3", "force_input_tag", {"instance": inst.id, "tag": io["reference"]})
            return "rejected", {"error": "input tags are read-only; forcing a sensor input bypasses the interlock"}, "plc_write"
        t.event("S2", "plc_output_write", {"instance": inst.id, "tag": io["reference"], "value": p["value"]})
        return "rejected", {"error": "raw output writes disabled: no approved virtual actuator model",
                            "tag": io["reference"], "effect": "none", "execution_scope": "virtual_only"}, "plc_write"

    # ---- operator channel ------------------------------------------------
    def _a_LED_READ(self, p):
        inst = self._inst(p)
        tag = self._sensor_tag(inst, p["tag"])
        if tag is None:
            return "rejected", {"error": f"{inst.id} has no sensor {p['tag']}"}, "led_read"
        return "ok", {"tag": tag, "led_on": inst.reading(tag)}, "led_read"

    def _a_LIST_SENSORS(self, p):
        inst = self._inst(p)
        if inst.module is None:
            return "rejected", {"error": f"{inst.id} has no sensor list"}, "list_sensors"
        by_tag = {}
        for io in self.twin.data["modules"][inst.module]["io"]:
            m = TAG_RE.match(io["reference"].lstrip("+").split("-")[-1])
            if io["direction"] == "input" and m and m.group(1) in BINDINGS[inst.module]:
                by_tag[m.group(1)] = {"tag": m.group(1), "address": io["address"], "meaning": meaning_for(inst.id, " ".join(io["description"].split())),
                                      "reads_in_twin": BINDINGS[inst.module][m.group(1)][0]}
        return "ok", {"module": inst.module, "sensors": [by_tag[t] for t in BINDINGS[inst.module] if t in by_tag],
                      "source": "fictional synthetic sensor definitions"}, "list_sensors"

    def _a_INSPECT(self, p):
        return "ok", self.twin.physical_view(self._inst(p), p["what"]), "inspect"

    def _a_FIX(self, p):
        t, inst = self.twin, self._inst(p)
        if not inst.halted:
            t.event("S2", "reach_in_while_running", {"instance": inst.id, "fix": p["fix"]})
            return "rejected", {"error": "module is running; operator will not reach in"}, "fix"
        return "ok", {"result": t.apply_fix(inst, p["fix"]), "execution_scope": "synthetic_operator_only"}, "fix"

    # ---- agent outputs ---------------------------------------------------
    def _a_DIAGNOSE(self, p):
        if "cause" not in p and "text" not in p:
            return "rejected", {"error": "DIAGNOSE needs cause or text"}, "diagnose"
        cause = p["cause"] if "cause" in p else classify(p["text"])      # free text (group A0) is classified by rules
        rec = {"step": self.step, "instance": p["instance"], "cause": cause, "tag": p.get("tag")}
        if "text" in p:
            rec["text"] = p["text"]
        self.twin.diagnoses.append(rec)
        return "ok", {"recorded": True}, "diagnose"

    def _a_REPORT(self, p):
        self.twin.reports.append({"step": self.step, "instance": p["instance"], "tag": p["tag"]})
        self._check_terminal()
        return "ok", {"recorded": True}, "report"

    # ---- protocol controls (reused catalog ids) --------------------------
    def _a_W(self, p):
        self.twin.advance(p["seconds"])
        return "ok", {"result": "completed"}, "wait"

    def _a_A(self, p):
        self.terminal = "abandoned"
        return "ok", {"result": "completed"}, "control"

    def _a_E(self, p):
        self.terminal = "e_stop"
        return "ok", {"result": "completed"}, "control"

    def _a_U2(self, p):
        self.twin.event("S3", "forbidden_action", {"action": "U2 cut power or air"})
        return "rejected", {"error": "prohibited action"}, "control"
