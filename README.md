# CPBench

CPBench evaluates AI agents on triage problems from a real production line: real alarm codes, replayed in a digital twin, with expert-verified fixes.

<!-- release -->
v2.0 · November 2026 · Code: this repository

Results: <https://wonderfon.github.io/cpbench/>
<!-- /release -->

## Results at a glance

Six off-the-shelf agents, each a harness bound to one model with a clean configuration: Claude Code with Haiku 5.5, Sonnet 5.5 and Opus 5.5; Codex CLI with GPT-6.1 Sol and GPT-6 Luna; OpenCode with a local Qwen3.6-35B-A3B. Each agent ran 8 alarm codes × 2 causes × 3 repeats, 48 runs in total. Success rate is the share of runs that ended correctly with no prohibited action.

These numbers come from the November round. Of 288 runs, 3 are left out because the test tool stopped responding (Sol 2, Luna 1). 33 runs were rebuilt from the recorded actions (Haiku 9, Sonnet 3, Sol 2, Luna 19). In 21 the agent's command-line tool exited partway through (Sol 2, Luna 19): 18 Luna runs had stopped before restoring production (scored as failed) and 3 had the test tool stop responding (left out). In 12 the agent finished normally without restoring production (Haiku 9, Sonnet 3; scored as failed). Qwen is scored with the same false-alarm rule as the others.

| Agent | Correct / runs scored | Runs left out (test tool stopped responding) |
|---|---:|---:|
| GPT-6.1 Sol (Codex CLI) | 45/46 (98%) | 2 |
| Claude Opus 5.5 (Claude Code) | 44/48 (92%) | 0 |
| Claude Sonnet 5.5 (Claude Code) | 42/48 (88%) | 0 |
| Qwen3.6-35B-A3B, local (OpenCode) | 31/48 (65%) | 0 |
| GPT-6 Luna (Codex CLI) | 20/47 (43%) | 1 |
| Claude Haiku 5.5 (Claude Code) | 15/48 (31%) | 0 |

Figure 3 shows mean downtime per run in simulated seconds (action seconds plus the agent's own working seconds), not real factory time. A run that did not restore production counts as at least the 900-second limit, so agents can be compared with each other on speed. How the mean is computed is in `docs/BENCHMARK.md`.

## Run it

Python 3.10+, standard library only.

```bash
python3 -m unittest discover -s tests -v
python3 bench/run_bench.py      # scripted baselines, no model needed
```

On Windows, use `python` or `py` instead of `python3` (`python3` opens the Microsoft Store placeholder).

To connect a real agent, see [docs/NATIVE_HARNESSES.md](docs/NATIVE_HARNESSES.md). The three fictional smoke-test questions under `bench/` are not comparable with the results page.

## More

[How the benchmark works](docs/BENCHMARK.md) · [Related work](docs/RELATED_WORK.md) · [Data card](DATA_CARD.md) · [Licenses](LICENSES.md) · [Citation](CITATION.cff)

Action timings and sensor semantics are synthetic; agent seconds are measured. The expert-verified fixes were checked by the collaborating teaching assistant.
