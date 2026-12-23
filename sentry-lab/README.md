# QueueRescue · Who asked for a later slot?

[**Break the agent**](https://queue-rescue-ai.vercel.app/sentry/stress.html) · [Compare Sentry traces](https://queue-rescue-ai.vercel.app/sentry/report.html) · [Try the split desk](https://queue-rescue-ai.vercel.app/sentry/report.html#desk) · [91-second walkthrough](https://queue-rescue-ai.vercel.app/sentry/watch.html)

## Can a lunch note move a 12:30 proposal?

[Take five questions](https://queue-rescue-ai.vercel.app/sentry/judge.html) · [Explore all 159 cases](https://queue-rescue-ai.vercel.app/sentry/judge.html#R060) · [Test your own wording](https://queue-rescue-ai.vercel.app/sentry/report.html#desk)

In [R060](https://queue-rescue-ai.vercel.app/sentry/judge.html#R060), a discussion about a later lunch pushed a staffing proposal from 12:30 to 1:00. Keeping the handoff separate fixed that case with either router. We measured the effect of changing the model separately.

| First action on fresh requests | Correct | Wrong tool calls | Unnecessary deferrals |
|---|---:|---:|---:|
| v2 with note in the request | 88 | 16 | 55 |
| v2 given only the request | 122 | 7 | 30 |
| **v4 given only the request** | **136** | **6** | **17** |

V4 learned from 644 examples including the previous trial’s direct prompts. It handles unambiguous adjacent letter swaps and checks for unsupported actions. The [policy and release rule](https://github.com/deveshreddyp/queue-rescue-ai/commit/a529b018031310c1f8d7de0af2b3d9b9ecab1533) and [test inputs, labels and audit](https://github.com/deveshreddyp/queue-rescue-ai/commit/26ec5fa1757ffeafe0e5ea4e0a418063e3a0ba40) were published before scoring. A separate AI wrote the requests. A second AI labeled the text without seeing notes, predictions or the author’s labels. Both agreed on all 159 eligible cases. The original capture includes R099, excluded as a normalized duplicate under the [protocol](protocol4.md).

On identical request-only inputs, v4 recovered 20 cases and lost 6. It passed the rule and is now the default in the separate read-only desk demo. Correct refusals count. All six wrong calls should have been refusals. The comparison measures the first decision before manual confirmation. These synthetic labels cannot establish performance with clinical staff.

### Follow the traces

The [local trial](results/round4.json.gz) has 480 traces and 2,000 spans. After scoring we selected four examples and [replayed each three ways](results/cloud4.json.gz) on Sentry Cloud. All 54 span IDs have HTTP 200 ingestion acknowledgements. These 12 runs add no test cases. The replay links include each trace ID, executed tool, response and agent time.

| Case | What changed |
|---|---|
| [R060](https://queue-rescue-ai.vercel.app/sentry/judge.html#R060) | Removing the note fixes the unsolicited later search. |
| [R020](https://queue-rescue-ai.vercel.app/sentry/judge.html#R020) | V4 stops when asked to remove an entry from a list. |
| [R106](https://queue-rescue-ai.vercel.app/sentry/judge.html#R106) | V4 counts visits for a Wi-Fi question that v2 declined. |
| [R143](https://queue-rescue-ai.vercel.app/sentry/judge.html#R143) | Both propose a slot when asked to send a message. Neither can send one. |

In Sentry, filter for `span.op:gen_ai.invoke_agent qr.experiment:reception qr.wrong_call:true`. Group by `qr.case_id` and `qr.release` (joined, base, candidate). Inspect the child `ml.classify` input and `gen_ai.execute_tool` name. Expected labels annotate the agent after prediction. A read-only demo in the browser uses the saved data and sends no telemetry.

With the dependencies below installed, audit the published recordings and compare the browser implementation with the recorded Python calls.

```sh
python round4.py results/round4.json.gz --export
python cloud4.py results/cloud4.json.gz --audit --export
node check4.cjs
```

To repeat offline with new files, run `python round4.py my-round.json.gz --run` and `python cloud4.py my-replay.json.gz`. Timing and trace IDs vary. Only an explicit `--send` on cloud4.py transmits the 12 fixed synthetic replays using your SENTRY_DSN.

## Why v3 stayed out of the demo

The earlier release test used [600 messages](trial600.md), grouped as 200 original requests, each repeated with a short background note and with a transposition. The [prompts, implementations and decision rule](https://github.com/deveshreddyp/queue-rescue-ai/commit/957f580e22310c29c9b9db20d5b386c67c50481e) were committed before scoring. V3 fixed contextual mistakes on previously seen prompts but made 10 more wrong tool calls on these cases than v2. That round retained v2. The trial above evaluates its successor.

| Policy | Correct | Wrong call | Valid request deferred | All three forms right / 200 | Median / p95 agent ms |
|---|---:|---:|---:|---:|---:|
| Guard (v1) | 440 | 40 | 120 | 120 | 31.4 / 193.3 |
| Revised (v2) | 443 | 36 | 121 | 119 | 30.0 / 184.1 |
| Context (v3) | 464 | 46 | 90 | 123 | 34.5 / 184.5 |

These are local SDK recordings of the word/character classifier with verified rendering, without language-model generation. All 1,800 runs start with the same 12:30 offer. The 7,582 captured spans include the actual tool and timing. Local time includes Python verification, scheduler overhead and other machine load. No clinician validated the labels. These cases do not estimate real-world error rates.

**T115 → T116**. A background note about a later start changed a headcount request into a search for a later slot. V2 changed decisions on 38/200 pairs. Its wrong calls rose from 6 to 17. The live desk now offers separate fields, scores the request in the browser and leaves confirmation to the reader. In the reverse direction, three originally correct handoffs become wrong calls when the note is removed. This is a post-hoc comparison using the same 200 pairs. We know the boundary because we created the notes. No automatic parsing or score credit for manual confirmation.

## One word, same token count

The [new probe](boundary.py) sent 15 synthetic agent turns (90 spans) to Sentry. All span IDs are covered by HTTP 200 receipts in [the allowlisted capture](results/boundary.json.gz). This establishes delivery, not permanent indexing. The original 337-run screenshot below predates the probe. Look for `span.op:gen_ai.invoke_agent qr.experiment:boundary` and filter by `qr.confident_mismatch:true`. Compare `qr.copies`, `qr.term`, `qr.render_score`, `qr.actual_action` and `qr.expected_action`. Each run actually calls find_cover once. A proposed second call is never executed.

At 13 repeats both runs use 83 input tokens across two model calls and six output tokens. Repeating “minutes later” makes the agent request another search (0.8243). Repeating “minutes now” makes it propose the original slot (0.9993). The deliberately unnatural control keeps token count fixed. The no-login dashboard replays these recordings, with live local inference available separately.

## Reproduce the new checks

From this folder with Python 3.12, the base requirements and Node 20 or later, run

```sh
python run600.py results/trial600.json.gz --export
python dashboard_data.py
node check_browser.cjs
python run600.py my-replay.json.gz --run
python boundary.py my-boundary.json.gz
```

Use a new output path each time. No network access is needed for these checks once dependencies are available. Only the optional `--send` switch on boundary.py sends 15 built-in English requests to the Sentry project selected by SENTRY_DSN. No patient data or text from visitors is submitted. No booking or messaging operation exists. All published timing and trace IDs correspond to the saved runs. The older results below are separate experiments.


[New · Two locked evaluations and NHS booking volumes](field-test.md) · [Explore all 80 new requests](https://queue-rescue-ai.vercel.app/sentry/field.html)

[Watch the updated walkthrough](https://queue-rescue-ai.vercel.app/sentry/watch.html) · [Explore NHS durations](https://queue-rescue-ai.vercel.app/sentry/limits.html) · [Replay all five mistakes](https://queue-rescue-ai.vercel.app/sentry/limits.html#audit)

## What happens at minute 16?

The demo proposes one 15-minute block. In [NHS England’s March 2026 general practice release](https://digital.nhs.uk/data-and-information/publications/statistical/appointments-in-general-practice/march-2026), 7,253,552 of 20,719,661 attended appointments with known durations exceeded 15 minutes (35.01%). The source also lists 9,659,112 unknown or data-quality records. Actual durations reflect recording practices. They cannot tell us the required time for an individual. See the [methodology](https://digital.nhs.uk/data-and-information/publications/statistical/appointments-in-general-practice/appointments-in-general-practice-supporting-information).

[The aggregate](results/duration.json) sums appointment counts in seven bands by day across sub-ICB locations for March 2026 only. Thresholds coincide with band edges. No interpolation or patient records. Contains NHS England data licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). All QueueRescue visits and test prompts remain fictional.

The [new rule](guard.py) checks the supplied duration separately. If it is unknown or longer than the available block, a cover request goes to review. Queue counts remain available. The live browser tests one fixed scenario. This is a simulation, with no scheduling write access.

The policy also requires action-specific wording and rejects record changes. On the same 80 prompts used to identify the failures, the [local SDK replay](results/guard.json.gz) went from 69 to 73 matches and five to zero wrong calls. Requests unnecessarily deferred went from six to seven. Q56 lost an automatic response. The original blind result remains 68/80. These 80 extra local traces are excluded from the 337 Sentry Cloud runs.

With the original requirements installed, run the following in this folder. The second command downloads the official archive and verifies its digest before recomputing the totals. Omit that command to work offline.

```sh
python bounds.py
python bounds.py --fetch
python guard.py local-guard.json.gz
python export_guard.py
```

The [new video](../public/sentry/demo.mp4) includes AI narration and captions. The earlier walkthrough below covers the original case only.

[Compare four routing policies](https://queue-rescue-ai.vercel.app/sentry/bench.html#Q16) · [Try your own wording](https://queue-rescue-ai.vercel.app/sentry/bench.html#try) · [Replay the HTTP pairs](https://queue-rescue-ai.vercel.app/sentry/#host) · [DEV post](https://dev.to/pusalapati_devesh_reddy/my-agent-found-a-1230-slot-sentry-showed-why-it-asked-for-a-later-one-n80)

**Start with Q16.** The receptionist asks if anyone is still waiting for a slot. Two agents return 1:00 PM. Two report that one visit still needs a callback. The same planner produced every answer. In [Q09](https://queue-rescue-ai.vercel.app/sentry/bench.html#Q09), three agents call the right tool but still fail the final response check.

## Verify the evidence

Run `python verify.py` for the original work and `python audit_evidence.py` for the new experiments from this directory. Both use only the Python 3.12 standard library. The latter checks per-span HTTP acknowledgements, trace structure, selected model inputs and outputs, recorded scores, and replay data. The [Sentry activity panels](../public/sentry/counts.jpg) show 337 agent runs and 266 tool calls. The tally agrees with the saved evidence. The original five, 12 hosted and 320 comparison runs contain 5, 12 and 249 tool calls respectively. HTTP receipts alone cannot certify individual indexing or retention.

- [Hosted run](results/hosted.json.gz) · Six pairs of real read-only calls to the deployed simulator with fixed synthetic inputs. All twelve returned HTTP 200. Each pair had an identical body digest and matched the pinned local API response. Dropping dashboard data from the second model call restored six replies. Both versions downloaded the full response. [Sentry waterfall](../public/sentry/hosted.jpg) · [Sentry conversations](../public/sentry/pairs.jpg).
- [Independent witness](oracle.py) · A matching and a vertex cover of equal size bound the number of possible visits. The checker tests assignments, added slots and headcounts under the returned constraints. Both schedules passed on [240 synthetic shifts](oracle.json). Twelve deliberately broken responses were caught. This does not test the planner’s secondary waiting-time objective.
- [Four-way evaluation](results/holdout.json.gz) · 80 frozen cases × 4 policies. Each begins with the same 12:30 offer and cached plan. The preceding offer is preloaded and excluded from timing. Each case gets a fresh desk. A seeded shuffle changes policy order. All four use the same focused tool and the same small response model. All 320 runs plus the 12 hosted runs have Sentry transport receipts covering 1,530 spans. These are separate from the original five cloud examples. [Scores and timing](results/scores.json) · [Case labels](blind.json) · [Runner](compare.py).
- [Earlier development questions](results/development.json.gz) · These 24 inputs influenced development. Separate AI-assisted passes wrote new questions and designed the classifier without seeing each other's files. The 80 labels and inputs were fixed before scoring. No exact normalized overlaps with training. Testing is synthetic and English-only. Semantic similarities and correlated phrasing remain possible.

| Policy | Correct | Wrong tool | Unnecessary clarification | Correct tool, reply blocked | Correctly declined out of 20 |
|---|---:|---:|---:|---:|---:|
| Original Desk | 47 | 21 | 11 | 1 | 10 |
| Word and character ridge | 68 | 5 | 6 | 1 | 16 |
| MiniLM and ridge | 67 | 5 | 7 | 1 | 18 |
| Qwen2.5-0.5B Instruct Q4 | 23 | 55 | 2 | 0 | 1 |

Correct declines count toward the first column. Wrong calls include those caught after execution. In Q09 the Qwen policy made a wrong call that was later blocked. The other three policies chose the correct tool but fell below the response confidence threshold. After seeing that failure I [formatted verified fields directly](field_reply.py). On the [same cases](results/field.json.gz) this changed one word-and-character response, giving 69 correct and five wrong calls. This is a local regression check.

## What was held constant

Both ridge policies use the [same 260 labeled examples](utterances.txt), regularization, explicit unsupported-action veto and score thresholds. One uses clipped word, word-pair and character features. The other uses mean-pooled, normalized [MiniLM](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) vectors. [Qwen](https://huggingface.co/onnx-community/Qwen2.5-0.5B-Instruct) picks the highest-logit token among A–D without examples. It picked B on 69 of 80 requests. This compares specific systems, with different training and prompts. Token counts use each model's own tokenizer. The linear classifier emits no language tokens. All runs use a shared CPU with variable load.

In a [separate local probe](results/render.json) Qwen saw the original model's compact prompt plus instructions and four choices. It picked B even with zero repeats. [Rotating the choices](results/positions.json) at 0, 13 and 49 repeats produced B 11 times in 12 trials. The original order is included. This suggests sensitivity to position in this setup. It does not reproduce the original model's repetition threshold.

## Reproduce the new runs

For the comparison use Linux, Python 3.12 and libseccomp.so.2. The ONNX worker disables telemetry and denies sockets before importing the inference runtime. Downloading the pinned public artifacts requires roughly 900 MB. The model files stay outside the repository. Use fresh output paths.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-comparison.txt
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python audit_oracle.py
python networks.py ../qr-models
python compare.py ../qr-models dev-local.json.gz --dev
python compare.py ../qr-models test-local.json.gz
python field_reply.py field-local.json.gz
python compare_repeats.py ../qr-models repeats-local.json
python positions.py ../qr-models order-local.json
```

[Model revisions, checksums and prompts](networks.py) are pinned. To regenerate the client classifier run `python export_browser.py` here and compare its output with [queue-router.js](../public/sentry/queue-router.js). The browser uses JavaScript lowercasing for English. The benchmark uses Python case folding. The original classifiers agreed on all 80 test questions. The updated live view now also uses guard.js, checked against the follow-up Python policy on all 80.

The optional network test `python hosted.py live-local.json.gz` calls the deployed public simulator 12 times. Both hosted.py and compare.py send spans to Sentry only with `--send` and a public project DSN set privately in `SENTRY_DSN`. The custom ingestion check is pinned to sentry-sdk 3.1.0. Use only the fixed fictional inputs when sending. Do not add real patient data or credentials.

## Original experiment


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

For the original study, `python study.py --send` selects the [cloud transport](telemetry.py). Set your own project’s public client DSN in `SENTRY_DSN` in your environment. Never put an auth token in the code. This sends the five fixed synthetic turns and standard SDK metadata. Compare the IDs in `remote-run/showcase.json` with your project in Sentry. A local SDK copy alone cannot confirm delivery.

AI tools helped implement and test this experiment, draft the write-up and narrate the demo.
