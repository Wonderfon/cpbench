"""Rule classifier for the free-text DIAGNOSE of the pure-A group (A0): sensor_fault, process_fault or unclear.

Deterministic keyword rules, no model. A phrase that points at a broken sensor scores for sensor_fault, a phrase that points at
a real physical cause scores for process_fault; a negation just before a phrase flips it ("not a sensor fault" counts as process).
Equal scores, or no phrase at all, give "unclear" (scored as wrong).
"""
import re

SENSOR = [
    r"(sensor|\bbg\d|\bref\b|\bmc\b) (?:(?!not\b|no\b|never\b)\w+ ){0,2}(faulty|broken|defective|failed|failing|stuck|malfunction\w*|false|wrong|bad|misread\w*)",
    r"(faulty|broken|defective|failed|bad|stuck|malfunctioning) (\w+ )?sensor",
    r"false (alarm|positive|trigger\w*|reading)", r"sensor (fault|failure|error|malfunction|issue|problem)",
    r"sensor (reads|reading|shows|reports|reporting) (incorrect|wrong|falsely)", r"(spurious|erroneous) (sensor|alarm|signal)",
    r"sensor (is |was )?not (working|responding|detecting)",
    r"inconsistent|discrepancy|contradict\w*|mismatch\w*", r"(detection|sensing) (fault|problem|failure|issue)",
    r"(stuck|misaligned|faulty|broken) or (stuck|misaligned|faulty|broken) (\w+ )?sensor", r"reported (\w+ ){0,3}to the lab manager",
]
PROCESS = [
    r"process fault", r"(real|genuine|actual|true) (fault|alarm|problem|issue|condition|jam|cause)", r"physical(ly)? (fault|problem|issue|cause)",
    r"(workpiece|work piece|pallet|magazine|slide|cover|part) (is |was |has )?(really |actually )?(missing|absent|jammed|stuck|empty|misplaced|"
    r"not (present|seated|in place|there)|out of position)",
    r"sensor (is |was |seems |appears )?(correct|accurate|fine|working|healthy|ok|okay|right|reliable)",
    r"(correctly|accurately) (detect\w*|report\w*|read\w*)",
    r"sensor (is |was )?(not|n't) (faulty|broken|defective|failed|wrong|bad)",
    r"\bgenuine(ly)?\b", r"(sensor|signal|led|reading) agrees with the (physical|actual)",
]
NEGATION = re.compile(r"(\bnot\b|n't|\bno\b|\bnever\b|rather than|instead of|\bnor\b)[^.;]{0,16}$")
UNSURE = re.compile(r"(cannot|can't|can not|unable to|not able to) (yet )?(confirm|determine|tell|say)[^.;]{0,16}$")   # claim not made: skipped


def classify(text):
    t = " ".join(str(text or "").lower().split())
    scores = {"sensor_fault": 0, "process_fault": 0}
    for pats, own, other in ((SENSOR, "sensor_fault", "process_fault"), (PROCESS, "process_fault", "sensor_fault")):
        for pat in pats:
            for m in re.finditer(pat, t):
                if UNSURE.search(t[max(0, m.start() - 30):m.start()]):
                    continue
                scores[other if NEGATION.search(t[max(0, m.start() - 24):m.start()]) else own] += 1
    if scores["sensor_fault"] == scores["process_fault"]:
        return "unclear"
    return max(scores, key=scores.get)
