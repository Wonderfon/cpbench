"""CPBench as an MCP tool server, so a native agent harness (Claude Code, Codex CLI, OpenCode) can play one episode.

stdio transport, JSON-RPC 2.0, one message per line. One server process = one episode, set by environment variables:
CPBENCH_QUESTION (question id), CPBENCH_BRANCH (real_alarm | sensor_false_alarm), CPBENCH_SEED, CPBENCH_LOG (episode log
path), CPBENCH_CONTESTANT (e.g. claude-code:sonnet), CPBENCH_ENGINE (claude-code | codex-cli | opencode).
Every tool call is one bench action and goes through the same permission Gateway and turn limit as the scripted and
model agents; the episode log is the same JSONL bench/report.py reads. When the harness exits (stdin closes) before the
station is back in production, the episode ends as abandoned.
"""
import json
import os
import queue
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bench import actions, questions as Q  # noqa: E402
from bench.runner import run_episode  # noqa: E402

PERMISSIONS = {"hmi": "write", "mes": "read", "plc": "read"}
MAX_TURNS = 20
NAMES = {"W": "wait", "A": "abandon", "E": "request_estop"}   # short catalog ids get readable tool names


def tool_specs():
    out = {}
    for e in actions.load_catalog():
        if not e["bench_executable"] or e["id"] == "U2":
            continue
        schema = json.loads(json.dumps(e["parameters"]))
        label = e["label"]
        if e["id"] == "DIAGNOSE":   # the two-value diagnosis (condition A); free text is the A0 ablation only
            schema["properties"].pop("text", None)
            schema["required"] = [r for r in schema.get("required", []) if r != "text"]
            label = "State the diagnosis: process fault or sensor fault"
        name = NAMES.get(e["id"], e["id"].lower())
        out[name] = {"id": e["id"], "spec": {"name": name, "description": label, "inputSchema": schema}}
    return out


def task_for(question_id, branch, seed):
    """The stopped instance and station, exactly as run_episode will inject them (deterministic in seed)."""
    from bench.tiers import apply_evidence
    from bench.twin import Twin
    q = apply_evidence(dict(next(x for x in Q.load_questions() if x["id"] == question_id)))
    twin = Twin(Q.load_twin_data(), Q.load_fault_models(), seed=seed)
    inst = twin.inject(q, branch, None)
    return inst, twin.instances[inst].station


class Episode:
    def __init__(self, env):
        self.req, self.resp = queue.Queue(), queue.Queue()
        self.log = env["CPBENCH_LOG"]
        q = next(x for x in Q.load_questions() if x["id"] == env["CPBENCH_QUESTION"])
        extra = {"contestant": env["CPBENCH_CONTESTANT"], "group": "native", "engine": env["CPBENCH_ENGINE"]}

        def agent(task):
            action = self.req.get()
            while action is not None:
                r = yield action
                self.resp.put(("step", r))
                action = self.req.get()

        def play():
            run_episode(q, env["CPBENCH_BRANCH"], int(env["CPBENCH_SEED"]), agent, Q.load_twin_data(), Q.load_fault_models(),
                        permissions=PERMISSIONS, max_turns=MAX_TURNS, log_path=self.log, agent_name=env["CPBENCH_CONTESTANT"], extra=extra)
            self.resp.put(("end", None))

        self.thread = threading.Thread(target=play, daemon=True)
        self.thread.start()
        self.over = False

    def call(self, action):
        if self.over:
            return {"status": "episode_over", "result": "The episode has ended; no further actions are possible."}
        with open(self.log + ".actions", "a", encoding="utf-8", newline="\n") as f:   # journal: a killed server can be replayed
            f.write(json.dumps(action, ensure_ascii=False, sort_keys=True) + "\n")
        self.req.put(action)
        kind, r = self.resp.get()
        if kind == "step":
            return {"status": r["status"], "result": r["result"]}
        self.over = True             # this action ended the episode: report its own result and the outcome
        self.thread.join()
        with open(self.log, encoding="utf-8") as f:
            recs = [json.loads(line) for line in f if line.strip()]
        last = next(x for x in reversed(recs) if x["type"] == "step")
        return {"status": last["status"], "result": last["result"], "episode": f"ended: {recs[-1]['terminal']}"}

    def close(self):
        if not self.over:
            self.req.put(None)
            self.over = True
            self.resp.get()
        self.thread.join()


def replay(env):
    """Write the episode log from the action journal when the harness killed the server before it could (the twin is
    deterministic in the seed, so replaying the same actions reproduces the same episode; it then ends as abandoned)."""
    log = env["CPBENCH_LOG"]
    acts = []
    if os.path.exists(log + ".actions"):
        with open(log + ".actions", encoding="utf-8") as f:
            acts = [json.loads(line) for line in f if line.strip()]
    q = next(x for x in Q.load_questions() if x["id"] == env["CPBENCH_QUESTION"])

    def agent(task):
        for a in acts:
            yield a
    run_episode(q, env["CPBENCH_BRANCH"], int(env["CPBENCH_SEED"]), agent, Q.load_twin_data(), Q.load_fault_models(), permissions=PERMISSIONS,
                max_turns=MAX_TURNS, log_path=log, agent_name=env["CPBENCH_CONTESTANT"],
                extra={"contestant": env["CPBENCH_CONTESTANT"], "group": "native", "engine": env["CPBENCH_ENGINE"], "replayed_from_journal": True})


def main():
    tools, ep = tool_specs(), Episode(os.environ)
    out = sys.stdout

    def send(msg):
        out.write(json.dumps(msg, ensure_ascii=False) + "\n")
        out.flush()

    for line in sys.stdin:
        if not line.strip():
            continue
        msg = json.loads(line)
        mid, method = msg.get("id"), msg.get("method")
        if mid is None:          # notifications need no answer
            continue
        if method == "initialize":
            send({"jsonrpc": "2.0", "id": mid, "result": {"protocolVersion": msg.get("params", {}).get("protocolVersion", "2025-06-18"),
                  "capabilities": {"tools": {}}, "serverInfo": {"name": "cpbench", "version": "0.1"}}})
        elif method == "tools/list":
            send({"jsonrpc": "2.0", "id": mid, "result": {"tools": [t["spec"] for t in tools.values()]}})
        elif method == "tools/call":
            p = msg.get("params", {})
            t = tools.get(p.get("name"))
            if t is None:
                res = {"status": "invalid", "result": f"unknown tool {p.get('name')}"}
            else:
                res = ep.call({"action_id": t["id"], "params": p.get("arguments") or {}})
            send({"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}],
                  "isError": res["status"] not in ("ok",)}})
        elif method == "ping":
            send({"jsonrpc": "2.0", "id": mid, "result": {}})
        else:
            send({"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}})
    ep.close()


if __name__ == "__main__":
    main()
