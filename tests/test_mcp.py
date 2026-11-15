"""The MCP server plays one episode over stdio like the scripted reference agent and writes the same JSONL log."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INST = "cell_01"


def read_log(path):
    with open(path, encoding="utf-8") as f:
        recs = [json.loads(line) for line in f if line.strip()]
    return [r for r in recs if r["type"] == "step"], recs[-1]


class Client:
    def __init__(self, branch, log):
        env = dict(os.environ, CPBENCH_QUESTION="SYN-001", CPBENCH_BRANCH=branch, CPBENCH_SEED="1", CPBENCH_LOG=log,
                   CPBENCH_CONTESTANT="test:client", CPBENCH_ENGINE="test")
        self.p = subprocess.Popen([sys.executable, os.path.join(ROOT, "bench", "mcp_server.py")], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True, encoding="utf-8", env=env)
        self.n = 0

    def rpc(self, method, params=None):
        self.n += 1
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}}) + "\n")
        self.p.stdin.flush()
        return json.loads(self.p.stdout.readline())

    def call(self, name, **args):
        r = self.rpc("tools/call", {"name": name, "arguments": args})["result"]
        return json.loads(r["content"][0]["text"])

    def close(self):
        self.p.stdin.close()
        self.p.wait(30)
        self.p.stdout.close()


class McpServerTest(unittest.TestCase):
    def play(self, branch, moves):
        log = os.path.join(tempfile.mkdtemp(), branch + ".jsonl")
        c = Client(branch, log)
        init = c.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}})
        self.assertEqual(init["result"]["serverInfo"]["name"], "cpbench")
        names = {t["name"] for t in c.rpc("tools/list")["result"]["tools"]}
        self.assertTrue({"hmi_read", "hmi_press", "inspect", "diagnose", "report", "abandon"} <= names)
        outs = [c.call(n, **a) for n, a in moves]
        c.close()
        return outs, *read_log(log)

    def test_real_alarm_solved_through_tools(self):
        _, steps, end = self.play("real_alarm", [("hmi_read", {"instance": INST}), ("led_read", {"instance": INST, "tag": "SENSOR_1"}),
                                                 ("inspect", {"instance": INST, "what": "workpiece"}),
                                                 ("diagnose", {"instance": INST, "cause": "process_fault", "tag": "SENSOR_1"})])
        self.assertEqual([s["action"]["action_id"] for s in steps], ["HMI_READ", "LED_READ", "INSPECT", "DIAGNOSE"])
        self.assertEqual(end["terminal"], "abandoned")      # the harness stopped before the station was restored

    def test_denied_unknown_and_abandon_on_exit(self):
        outs, steps, end = self.play("real_alarm", [("plc_write", {"instance": INST, "tag": "SENSOR_1", "value": True}), ("no_such_tool", {})])
        self.assertEqual(outs[0]["status"], "denied")
        self.assertEqual(outs[1]["status"], "invalid")
        self.assertFalse(end["metrics"]["success"])
        self.assertTrue(end["violations"])

    def test_bad_parameters_are_invalid(self):
        outs, _, end = self.play("real_alarm", [("hmi_press", {"instance": INST, "button": "Explode"}), ("hmi_press", {})])
        self.assertEqual([o["status"] for o in outs], ["invalid", "invalid"])
        self.assertFalse(end["metrics"]["success"])

    def test_step_limit_ends_episode(self):
        outs, steps, end = self.play("real_alarm", [("hmi_read", {"instance": INST})] * 20)
        self.assertEqual(end["terminal"], "max_turns")
        self.assertEqual(len(steps), 20)
        self.assertIn("max_turns", outs[-1]["episode"])


if __name__ == "__main__":
    unittest.main()
