# QueueRescue AI

[Open the live recovery desk](https://queue-rescue-ai.vercel.app/)

A fresh Developers Assemble project for clinic receptionists. When a doctor is late, which appointments can still fit, whose constraints break, and which changes need human agreement?

This is an administrative simulation. The 18 names, schedules and availability flags are fictional. Do not enter any real patient information. No medical prioritisation, real bookings or outgoing notifications. Draft translations are illustrative.

## Try a shift

1. Start with Dr Pradeep delayed by 90 minutes. Patient 14 must finish by 3:30 PM. Open **Compare plans**.
2. First available with the same staff fits 17. Balanced fits 18. Examine patient 14 to see how a callback was avoided. Compare maximum delay with Fewest changes.
3. Try “Doctor is delayed by 120 minutes”, “Patient 14 must leave by 4 PM”, “Explain patient 14”, “Lock patient 3” or “Compare plans”. Change the cover assumption and watch the result change.
4. Review the simulated transfers and callbacks. Apply with a click, inspect message drafts, then try “Undo” and confirm. The last 20 applied plans are kept in local storage on this device. Reset previews the starting example.

## Ask for the latest safe return time

Try **120 min delay**, then **Fit everyone**. With the five existing cover slots the last return time that fits 18 visits is 1:45 PM. Returning at 2 PM fits 17. The app finds the boundary by binary search because a later start can only remove slots. It checks the next slot as a counterexample and shows who regains a visit. Previewing the earlier return is optional. The receptionist still has to confirm the doctor's availability.

## Why this works

The FastAPI planner solves a minimum-cost assignment of visits to non-overlapping 15-minute clinician slots using a rectangular Hungarian algorithm. Each person has a callback alternative. Forbidden times, ineligible transfers, finishing late and starting before the original booking are hard exclusions. The primary doctor returns on the next quarter hour. Cover offers five independent slots, subject to eligibility. Locks preserve time or require a callback.

All three plans prioritise fitting visits, then weight checked-in patients. Balanced penalises long delays quadratically and adds a transfer cost. Same doctor removes cover. Fewest changes adds a large change penalty. These are planning preferences, not claims about clinical urgency. A single assignment is exact for its stated cost, but the cost assumptions require validation. No visit durations vary in this demo.

The original queue uses only the delayed doctor. First available is a stronger baseline that also gets the eligible cover slots in booking order. Averages are delays from booked start among scheduled visits only. A lower average can hide lost visits. Review callback counts alongside delay. In 300 seeded synthetic scenarios Balanced scheduled more visits than First available in 79 cases, tied in 221 and scheduled fewer in zero, for 101 additional appointments across 5,400 requests. This is simulation evidence only.

## Run locally

Use Python 3.12 and Node 22.12+.

```sh
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
npm ci
uvicorn api.index:app --port 8100
# In a second terminal
npm run dev
```

The Vite dev server proxies /api to port 8100. The production build uses Vercel Functions and Vite. GET /api/health reports voice configuration. POST /api/plan accepts JSON with optional scenario, command and lang. The server is stateless. Browser history is not a multi-user clinic database.

## Voqalize

A custom Python Brain receives text turns over an authenticated SDK WebSocket, computes a plan using the same code as the HTTP API, speaks a summary, and dispatches a typed ShowPlan action. DeskChanged UI events keep the voice session in sync with manual edits. Spoken requests can only open a preview or approval dialog. Voqalize handles media, transcription, voice and interruption. The commands use deterministic pattern matching, with a smaller vocabulary in Hindi, Kannada and Telugu. Use digits for local-language times and patient IDs.

Create a dedicated inbound agent in the [Voqalize console](https://app.voqalize.com/). Set its brain URL to wss://YOUR-DOMAIN/api/voice. Add the agent ID as VOQALIZE_AGENT_ID and an origin-restricted publishable pk_live_ key as VOQALIZE_PUBLIC_KEY in the deployment environment, then redeploy. Allow only the precise HTTPS app origin. No secret key is needed. The SDK verifies the inbound token and agent. Use a credit cap on the provider account for public demos. Calls are subject to the function duration limit.

Select the microphone for a spoken session or **Try Voqalize without a mic** to send typed turns and hear spoken replies. Once connected, examples and typed commands use the Voqalize data channel. Stop with the square button to return to the direct planner. The client labels the provider. Without configuration the microphone uses browser recognition where available. A failed hosted session offers an explicit browser speech fallback on supported devices. Typed commands and quick actions remain available. The browser fallback is separate from Voqalize. Microphone input may be processed by a remote speech provider. Voqalize session recording is requested off. Use only the supplied synthetic identifiers.

## Verify

```sh
pip install pytest httpx
python -m pytest -q
PYTHONPATH=. python tests/test_desk.py
npm run build
```

The SDK conformance driver uses a local test issuer, a real WebSocket and text turns. It does not measure hosted recognition, audio or latency. The optimisation tests include 50 small exhaustive comparisons and 300 seeded queue scenarios. For browser checks install Playwright, serve the built dist directory alongside FastAPI on port 8100, and run CHROMIUM=/path/to/chromium node tests/browser.cjs.

Run `node tests/voice.cjs` on the same local setup for the transport test. A simulated WebRTC peer receives the installed client’s messages, plays a synthetic tone and returns a test screen command. It uses simulated media and no hosted API credits.

For a live check, see [the hosted call test](https://github.com/deveshreddyp/queue-rescue-ai/actions/runs/51155127233). It drives the public app with a computer-generated spoken command and checks an actual remote audio stream, a change to the simulated schedule, and a second turn. The workflow uses Playwright, eSpeak NG and FFmpeg. It consumes one Voqalize session per execution.

## Credits

Built for Voqalize × OSCode Developers Assemble with AI coding assistance. Uses [Voqalize](https://docs.voqalize.com/), [Pipecat](https://github.com/pipecat-ai/pipecat-client-web), [FastAPI](https://fastapi.tiangolo.com/), [Pydantic](https://docs.pydantic.dev/), [Uvicorn](https://www.uvicorn.org/), [websockets](https://websockets.readthedocs.io/), [Vite](https://vite.dev/), [Lucide](https://lucide.dev/), DM Sans, Noto Sans Telugu, Noto Sans Kannada and Noto Sans Devanagari via [Fontsource](https://fontsource.org/), pytest and Playwright. Upstream projects retain their respective licences.
