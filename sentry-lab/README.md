# QueueRescue · Who asked for a later slot?

[Try the model in your browser](https://queue-rescue-ai.vercel.app/sentry/) · [Watch the 68-second demo](https://youtu.be/DCl2F37PnFU) · [Inspect the five recorded traces](results/sentry-run.json)

The receptionist asked for extra cover. The planner found 15 minutes at 12:30 PM. The second model call requested another search. Sentry showed one successful tool call and zero errors. The guard stopped that second request before it ran.

**Try this first.** In the browser’s word test, choose “later” and compare 8, 9, 11 and 13 copies. At 9 the proposal falls below the 0.80 cutoff. At 11 the model switches to `next_cover`. At 13 the wrong action clears the cutoff. Only the check against the planner keeps it out. The model runs locally in your browser. The trace and follow-up views replay saved data.

## Audit the results without installing packages

From the repository root, run these commands with Python 3.12.

```sh
cd sentry-lab
python verify.py
```

The script reads the compressed JSON directly and checks the model and planner digests, span relationships, token counts, outcomes, timings and controls. No account, API key or network connection is needed for this check.

| Input to the model | Matches on 96 shifts | Median input tokens | Median agent time | p95 |
|---|---:|---:|---:|---:|
| Dashboard plus decision fields | 0 | 9,051.5 | 40.8 ms | 115.8 ms |
| Decision fields, same work | 88 | 55 | 31.8 ms | 103.0 ms |
| Decision fields, focused tool | 88 | 55 | 5.1 ms | 28.3 ms |

The same 96 shifts ran in each version, with randomized version order. In every version eight prompts stopped before a tool ran. On the baseline, the 88 successful tool calls led to 79 requests for another tool and nine clarification responses. All 88 failed the reply check. A second run reproduced every decision and token count. Its baseline and focused medians were 81.1 and 10.7 ms. Timings exclude the UI and network delivery. Local inference had no model API fee. Hardware and energy costs were not measured.

## Reproduce the experiments

Continue from `sentry-lab`. The pinned planner and trained weights are included. Activate the virtual environment with `.venv\Scripts\Activate.ps1` in Windows PowerShell.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python reproduce.py
```

The last command runs 14 tests, a five-turn demonstration, the 288 benchmark trials, 3,900 word probes and the separate follow-up checks on a temporary copy. It compares fresh results against recorded evidence and leaves this directory unchanged. To exercise the local desk, run `python app.py` and open [127.0.0.1:8719](http://127.0.0.1:8719).

## What each result establishes

- **Sentry.** [The Python instrumentation](agent.py) records a task, an agent and, on completed turns, two model calls around one tool. [The five SDK copies](results/sentry-run.json) correspond to traces checked in Sentry. The dashboard trace starts with `c0efbbb91d67`. Its 115-byte tool summary represents a 22,675-byte payload. See `qr.summary_only`, `qr.payload_bytes` and `qr.minutes_later`. The focused trace starts with `86057dba65f9`. The three focused turns share a conversation ID and total 185 tokens. [The offline demo](results/showcase.json) has different IDs.
- **Benchmark.** [The original study](study.py) checks tool, shift state and result fields against the planner. The [summary](results/study.json), [individual trials](results/trials.json.gz) and [repeat](results/repeat/) use fresh conversations, including for later searches. Three of 12 prompts occurred in training.
- **Follow-up.** [The new guard](agent.py) requires an offer already shown in the same shift before allowing a later search. On [24 new phrasings](fresh_prompts.json), eight follow-ups and 16 opening turns yielded 18 matches in both versions. Wrong answers dropped from three to one as clarifications rose from three to five. After an offer was shown before every request, both versions made three mistakes. The [regression checks](followup.py) and [saved local spans](results/followup.json.gz) use examples that informed the guard.
- **Scope.** The [4,212-parameter model](router.py) pools words without preserving order. The 996 training examples and all appointments are synthetic. This experiment reuses the [original QueueRescue planner](https://github.com/deveshreddyp/queue-rescue-ai/tree/33bf7418eb0960704dba1c2cf31e9b5693c76d0e/rescue). It cannot book a visit. The results describe a simulator.

### Optional Sentry Cloud run

Only `python study.py --send` selects the [cloud transport](telemetry.py). Set your own project’s public client DSN in `SENTRY_DSN` in your environment. Never put an auth token in the code. This sends the five fixed synthetic turns and standard SDK metadata. Compare the IDs in `remote-run/showcase.json` with your project in Sentry. A local SDK copy alone cannot confirm delivery.

AI tools helped implement and test this experiment, draft the write-up and narrate the demo.
