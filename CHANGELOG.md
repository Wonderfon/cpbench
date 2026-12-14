# Changelog

What changed in CPBench, newest first. Dates are 2026. Scores below are on the eight real alarm codes (6 agents × 8 codes × 2 causes × 3 repeats).

## 2026-12-14: hosted replays and page labels (v2.1)
- The server-hosted twin offers November replays for five agents and 48 Qwen replays from a December rerun, labelled separately from Figure 1. The downloadable package still excludes the twin and replay files.
- Page and README release labels now match v2.1; fixed-script notes use the same full width as the chart cards.
- The page explains Repeat and Ignore for now, states 48 runs per agent near the title, and clarifies that it uses a software twin of a real assembly line. The question heading and all scores are unchanged.

## 2026-12-12: clearer results and documentation (v2.1)
- Figure 1 now states real-fault and sensor-false-alarm results separately; the fixed-script notes have their own section.
- Figure 3 uses the same agent names and bar colour as Figure 1.
- Public documentation is shorter and includes five additional related works.
- Scoring rules, run data, success rates, safety counts and downtime values are unchanged from v2.0. The twin and its replays are unchanged.

## 2026-11-15: v2.0, the second version (published 2026-11-15)
- README, page, Limits and CITATION.cff all say v2.0.
- The page now shows the November round: Claude Code agents ran on 9 November, Codex agents on 12 November and Qwen on 13 November. Sol 45/46, Opus 44/48, Sonnet 42/48, Qwen 31/48, Luna 20/47, Haiku 15/48 (counted runs).
- New Figure 3: mean downtime per agent in simulated seconds. A run that did not restore production counts as at least the 900-second limit.
- 3 runs are left out because the test tool stopped responding (Sol 2, Luna 1). 33 runs were rebuilt from the recorded actions.
- ATTRIBUTION.md no longer has an Acknowledgements section. The scripted-baseline notes no longer promise a later release of replay data.
- A contents list on the side (a top bar on phones). The twin and its replays still play the earlier round.

## 2026-11-05: safety audit on the page, scripts held to the same rule
- The results page has a new Figure 2: the share of each agent's runs in which no prohibited action happened (six audit rules, one count per rule).
- The four fixed scripts now go through the same audit. `blind_fix` drops from 24/48 to 0/48: it presses Repeat without checking, so none of its runs count as correct. The other scripts are unchanged (reference 48/48, ignore 0/48, plc_force 0/48).
- `results/scripted_baselines.jsonl` keeps the twin scorer's old verdict as `scored_success` next to the new `success`.
- The page has a Contributors list and a contact address; the Team placeholder and Acknowledgements are gone.

## 2026-11-04: scripted baselines, virtual lab PC
- Four fixed scripts (reference, ignore, blind_fix, plc_force) run on the same 48 runs as the agents, with no model: see the scripted-baseline section on the [results page](https://wonderfon.github.io/cpbench/#scripted-baselines).
- This code package does not include the playable twin or agent replays. The public results page runs the server-hosted twin.

## 2026-11-03: results page v1
- One column, a written explanation under Figure 1, and the first-person twin embedded in the page.

## 2026-10-31: the twin comes back
- The seven-station twin (real layout, real alarm codes) is back online and can be played on the results page.

## 2026-10-29: false-alarm rescore
- Runs where an agent fixed the healthy part during a false alarm are rescored as wrong. At the time, the page's success rates (Sol 100%, Opus 90%, Sonnet 77%, Qwen 63%, Luna 50%, Haiku 31%) came from this rule.

## 2026-10-28: first export package
- Python package with three fictional smoke-test questions, a scripted-baseline runner, an MCP tool server and the native-harness guide.
- Results page, data card, related-work notes, licences and citation file.
