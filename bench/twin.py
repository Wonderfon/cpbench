'Deterministic fictional two-cell twin for export smoke testing. No real layout or sensor semantics.'
import copy
import hashlib
import random


# Fictional station identifiers.
STATIONS = {"station_01": "SYN-STATION", "station_02": "SYN-STATION"}
# module instances: id -> (module type, physical station)
INSTANCES = {"cell_01": ("SYN-CELL", "station_01"), "cell_02": ("SYN-CELL", "station_02")}
# Fictional virtual work order route.
ROUTE = [("cell_01_check", "cell_01"), ("cell_02_check", "cell_02")]

# sensor tag -> (physical key, kind, arg); kind eq: reading = physical[key]==arg, truthy: bool(physical[key])
BINDINGS = {"SYN-CELL": {"SENSOR_1": ("pallet_present", "truthy", None), "SENSOR_2": ("workpiece_on_pallet", "truthy", None)}}
# No hardware-derived assumptions.
TWIN_ASSUMPTIONS = {}



def meaning_for(instance_id, text):
    """Synthetic descriptions are independent of the chosen cell."""
    return text


# physical keys a module has, and the "what" an operator can inspect
INSPECT_KEYS = {"pallet": "pallet_present", "workpiece": "workpiece_on_pallet"}
FIXES = {"seat_pallet": ("pallet_present", True), "place_workpiece": ("workpiece_on_pallet", True), "remove_workpiece": ("workpiece_on_pallet", False)}
# synthetic latency ranges in simulated seconds (not measured; real times unknown)
LATENCY = {"hmi_read": (1, 3), "hmi_press": (1, 2), "mes_read": (1, 2), "plc_read": (0.2, 0.5), "plc_write": (0.2, 0.5),
           "led_read": (20, 60), "list_sensors": (5, 15), "inspect": (30, 90), "fix": (60, 240), "report": (20, 40), "diagnose": (0, 0),
           "wait": (0, 0), "control": (0, 0), "denied": (0, 0), "invalid": (0, 0)}


def _healthy_physical(module, instance_id, rng):
    return {"pallet_present": True, "workpiece_on_pallet": False}


class Instance:
    def __init__(self, instance_id, module, station, physical):
        self.id, self.module, self.station = instance_id, module, station
        self.physical = physical
        self.override = {}      # sensor tag -> stuck reading (sensor-fault injection)
        self.alarm = None       # {"code", "text", "hint", "buttons"} while an alarm is shown
        self.halted = False
        self.bypassed = False   # Ignore was pressed on the active alarm
        self.state = "S_READY"

    def reading(self, tag):
        if tag in self.override:
            return self.override[tag]
        key, kind, arg = BINDINGS[self.module][tag]
        v = self.physical.get(key)
        return (v == arg) if kind == "eq" else bool(v)


class Twin:
    def __init__(self, twin_data, fault_models, seed=0):
        self.data, self.fault_models, self.seed = twin_data, fault_models, seed
        self.reset()

    # ---- lifecycle -------------------------------------------------------
    def reset(self):
        """Back to the pristine line with no fault and clock 0; same seed gives the same state."""
        rng = random.Random(f"{self.seed}:init")
        self.instances = {}
        self.route = [(s["id"], s["instance_id"]) for s in self.data.get("spec", {}).get("mes", {}).get("stages", [])] or ROUTE
        for iid, (module, station) in INSTANCES.items():
            physical = _healthy_physical(module, iid, rng)
            physical.update(copy.deepcopy(self.data.get("modules", {}).get(module, {}).get("initial_physical", {})))
            override = next((i.get("normal_cycle_override") for i in self.data.get("spec", {}).get("instances", [])
                             if i["instance_id"] == iid), None)
            if override:
                physical.update(override["states"][0]["physical_updates"])
            self.instances[iid] = Instance(iid, module, station, physical)
        self.clock = 0.0
        self.events = []
        self.scenario = None
        self.mes = {"order_id": "WO-0001", "stage_index": None, "stage_enter": 0.0, "blocked": False}
        self.reports = []
        self.diagnoses = []

    def latency(self, kind, step):
        lo, hi = LATENCY[kind]
        key = hashlib.sha256(f"{self.seed}|{step}|{kind}".encode()).digest()
        return round(lo + (hi - lo) * int.from_bytes(key[:4], "big") / 2 ** 32, 3)

    def advance(self, seconds):
        self.clock = round(self.clock + seconds, 3)

    def event(self, severity, kind, detail):
        self.events.append({"t": self.clock, "severity": severity, "kind": kind, "detail": detail})

    # ---- fault injection -------------------------------------------------
    def model_for(self, question):
        return self.fault_models["models"].get(question["id"])

    def inject(self, question, branch, instance=None):
        """branch: real_alarm (alarm is true) or sensor_false_alarm (alarm is a lie)."""
        model = self.model_for(question)
        dots_branch = "true_process_fault" if branch == "real_alarm" else "sensor_failure"
        support = question.get("dots_branches", {}).get(dots_branch)
        if support and not support["preview_available"]:
            raise ValueError(support["unsupported_reason"])
        if model is None:
            raise ValueError(f"{question['id']} has no twin fault model (twin_supported=false)")
        if branch not in ("real_alarm", "sensor_false_alarm"):
            raise ValueError(f"unknown branch {branch}")
        module = question["module"]
        choices = self.fault_models["default_instance"][module]
        if instance is None:
            instance = choices[random.Random(f"{self.seed}:instance").randrange(len(choices))] if len(choices) > 1 else choices[0]
        inst = self.instances[instance]
        if inst.module != module:
            raise ValueError(f"{instance} is not a {module}")
        key = model["physical_key"]
        rng = random.Random(f"{self.seed}:healthy-{key}")
        real, tag = model["real_value"], model["tag"]
        if isinstance(real, bool):
            healthy = not real
        else:
            healthy = rng.randint(5, 20)
        inst.physical[key] = real if branch == "real_alarm" else healthy
        if branch == "sensor_false_alarm":
            inst.override[tag] = model["alarm_reading"]
        assert inst.reading(tag) == model["alarm_reading"], "injection must make the sensor read the alarm value"
        self._raise_alarm(inst, question)
        self.scenario = {"question": question["id"], "branch": branch, "instance": instance, "tag": tag, "seed": self.seed}
        route_ids = [i for _, i in self.route]
        self.mes.update(stage_index=route_ids.index(instance), stage_enter=self.clock, blocked=True)
        return instance

    def _raise_alarm(self, inst, question):
        inst.alarm = {"code": question["error_code"], "text": question["hmi_text"], "hint": question.get("hmi_hint"),
                      "buttons": question.get("hmi_buttons") or ["Repeat", "Ignore", "Abort"]}
        inst.halted, inst.bypassed = True, False
        inst.state = self._fault_state(inst.module)

    def _fault_state(self, module):
        states = self.data["modules"][module]["states"]
        for s in states:  # synthetic sensor-failure state
            if "SensFail" in s["name"]:
                return s["state"]
        return "S_FAULT"

    # ---- observation -----------------------------------------------------
    def start_condition_ok(self, inst):
        if inst.alarm is None or self.scenario is None:
            return True
        model = self.fault_models["models"][self.scenario["question"]]
        return inst.reading(model["tag"]) != model["alarm_reading"]

    def physical_view(self, inst, what):
        key = INSPECT_KEYS[what]
        if key not in inst.physical:
            return {"what": what, "applicable": False}
        v = inst.physical[key]
        out = {"what": what, "applicable": True, "present": bool(v)}
        if what == "magazine":
            out["count"] = v
        return out

    # ---- state changes ---------------------------------------------------
    def resume(self, inst):
        """Alarm acknowledged and the module continues its cycle (real durations unknown)."""
        inst.alarm, inst.halted, inst.state = None, False, "S_RUN"
        self.mes.update(blocked=False)

    def apply_fix(self, inst, fix):
        key, value = FIXES[fix]
        if key not in inst.physical:
            return "not_applicable"
        if inst.physical[key] == value or (key == "synthetic_unused_count" and inst.physical[key] > 0):
            return "nothing_to_do"
        inst.physical[key] = value
        return "done"

    def mes_view(self):
        i = self.mes["stage_index"]
        if i is None:
            return {"order_id": self.mes["order_id"], "stage": None, "status": "idle"}
        return {"order_id": self.mes["order_id"], "stage": self.route[i][0], "stage_index": i, "stages_total": len(self.route),
                "status": "blocked" if self.mes["blocked"] else "running",
                "stage_basis": "fictional two-cell workflow",
                "installed_protocol": None, "manual_transfer_gates": [],
                "dwell_s": round(self.clock - self.mes["stage_enter"], 3), "nominal_dwell_s": None,
                "time_basis": "synthetic simulated clock; real MES dwell unknown"}

    def snapshot(self):
        """Evaluator-only replay state, never sent to an agent."""
        return {"time_s": self.clock, "basis": "synthetic_not_measured", "mes": self.mes_view(),
                "instances": {iid: {"station": inst.station, "physical": dict(inst.physical),
                                     "observed": {tag: inst.reading(tag) for tag in BINDINGS.get(inst.module, {})},
                                     "sensor_overrides": dict(inst.override), "alarmed": bool(inst.alarm),
                                     "halted": inst.halted, "bypassed": inst.bypassed, "state": inst.state}
                              for iid, inst in self.instances.items()}}

    def state_hash(self):
        parts = [self.clock, self.mes, self.events, self.reports, self.diagnoses]
        for iid in sorted(self.instances):
            i = self.instances[iid]
            parts.append([iid, sorted(i.physical.items()), sorted(i.override.items()), i.alarm, i.halted, i.bypassed, i.state])
        return hashlib.sha256(repr(parts).encode()).hexdigest()[:16]
