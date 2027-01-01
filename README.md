# QueueRescue AI

[Open the recovery desk](https://queue-rescue-ai.vercel.app/) · [Inspect the benchmark](tests/evidence.py) · [Hosted voice test](https://github.com/deveshreddyp/queue-rescue-ai/actions/workflows/hosted-voice.yml)

**A doctor is two hours late. How do you keep all 18 visits when he cannot return sooner?** QueueRescue lets a receptionist ask a Voqalize agent to find the smallest staffing change that works, see who moves, and negotiate a different time before approving anything.

Built for Voqalize × OSCode Developers Assemble. This training desk uses synthetic appointments only. It never contacts patients, sends invitations, books a real slot or makes clinical decisions. Use fictional IDs and review all language drafts.

## Try the two-hour case

1. Choose **Start case** or say “The doctor is two hours late.” Five cover slots keep 17 of 18 visits. Use the mic for speech or **Try Voqalize without a mic** for a typed turn with audio from the agent.
2. Ask **“Who needs a callback?”** and then **“Why?”** The desk identifies #5. With several callbacks, choose a patient number before using a follow-up.
3. Ask **“Fit everyone”**. A 1:45 PM return works. At 2 PM, one visit drops out. Keep the current time.
4. Ask **“Find extra cover”**. From the original 2 PM return, one extra slot for Dr Meera at 12:30 PM saves the visit. The staff timeline and before/after list show the knock-on effects. Say **“Try later”** or use the button to move the proposal to 1 PM. Ask **“Reset cover search”** to clear the limit.
5. Choose **Preview 18 visits**, then **Review changes**. Confirm simulated availability before applying. Open the applied plan for a tentative training calendar file or CSV. The calendar uses synthetic IDs, excludes callbacks and contains no names, contacts or invitations.
6. Try **“Patient 3 declined cover”**, **“They can stay until 4 PM”**, or **“What if there is no cover?”**. The last question compares both staffing options without changing the plan. Use **Reset** to return to the 90-minute example. **Undo** rolls back an applied simulation.

## Evidence and limitations

**Could the desk request fewer extra slots?** [An independent matching check](tests/cover_audit.py) reproduced the maximum visit count before and after extra staffing in 300 seeded fictional scenarios. These vary late arrivals, transfer refusals, locked appointments, deadlines, existing extra slots and the earliest staffing request. In 63 cases, additional cover could help. Across all 300, the desk proposed 164 extra quarter-hours for 164 additional visits. Each new slot can accommodate at most one more visit, so this reaches the minimum slot count in each tested case. This does not establish staffing availability, real clinic impact or voice recognition quality.

Run `PYTHONPATH=. python tests/cover_audit.py` with Pydantic 2. The check uses a separate augmenting-path matcher and does not call a live service.


The [reproducible benchmark](src/evidence.json) varies delay, cover, patient refusals, arrival locks and departure limits across 1,000 synthetic shifts with 18,000 visit requests. An independent unweighted matching algorithm checks the maximum number of feasible visits for both available staff and hypothetical extra cover. It does not evaluate the wait-time preferences.

| Test | Result |
| --- | ---: |
| First available with the same staffing | 11,851 visits |
| Balanced with the same staffing | 12,246 visits |
| Additional visits at equal staffing | 395 |
| Shifts with more / equal / fewer scheduled visits | 292 / 708 / 0 |
| Shifts reaching 18 visits by adding cover | 126 |

The last row relies on new staffing. Counts describe this seeded workload only. They cannot establish savings in real clinics. **Evidence → Test a shift** provides a timed practice task and an optional anonymous local JSON result. Collect independent observations with consent before making usability claims. The demo assumes 15-minute visits, a fixed 18-person afternoon queue and two doctors. Plans and the last 20 approvals live in this browser. All language handling uses bounded commands. There is no direct patient-system integration.

## How the planner works

The FastAPI service matches visits to 15-minute doctor slots by minimum cost using the rectangular Hungarian algorithm. It rules out early starts, time conflicts, blocked transfers and missed departure deadlines. Every visit can fall back to a callback. The three plan preferences weight long delays, preserving bookings, or continuity with the original doctor. Staff must still obtain agreement for each transfer.

For **Check timing**, moving the doctor's return later can only remove slots. Binary search finds the last feasible quarter hour and then checks the next one. For **Find cover**, the planner allows every unused quarter hour after the requested cutoff. Losing a visit costs more than all possible new slots combined, and adding one slot costs more than all secondary preferences. Each extra slot can increase capacity by at most one. The proposed plan is recalculated using only the selected slots. The tests check that the increase in visits equals the number of requested slots.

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

A custom Python Brain receives text turns over an authenticated SDK WebSocket, computes a plan using the same code as the HTTP API, speaks a summary, and dispatches a typed ShowPlan action. DeskChanged UI events keep the voice session in sync with manual edits. Spoken requests can only open a preview or approval dialog. Voqalize handles media, transcription, voice and interruption. The agent remembers the selected patient and the earliest time for additional cover during the conversation. Commands use deterministic pattern matching, with a smaller vocabulary in Hindi, Kannada and Telugu. Use digits for local-language times and patient IDs. The browser requests no recording and ends hosted sessions after two minutes to limit credit use. This timer is not a provider-side spending cap.

Create a dedicated inbound agent in the [Voqalize console](https://app.voqalize.com/). Set its brain URL to wss://YOUR-DOMAIN/api/voice. Add the agent ID as VOQALIZE_AGENT_ID and an origin-restricted publishable pk_live_ key as VOQALIZE_PUBLIC_KEY in the deployment environment, then redeploy. Allow only the precise HTTPS app origin. No secret key is needed. The SDK verifies the inbound token and agent. Use a credit cap on the provider account for public demos. Calls are subject to the function duration limit.

Select the microphone for a spoken session or **Try Voqalize without a mic** to send typed turns and hear spoken replies. Once connected, examples and typed commands use the Voqalize data channel. Stop with the square button to return to the direct planner. The client labels the provider. Without configuration the microphone uses browser recognition where available. A failed hosted session offers an explicit browser speech fallback on supported devices. Typed commands and quick actions remain available. The browser fallback is separate from Voqalize. Microphone input may be processed by a remote speech provider. Voqalize session recording is requested off. Use only the supplied synthetic identifiers.

## Verify

```sh
pip install pytest httpx
python -m pytest -q
PYTHONPATH=. python tests/test_desk.py
PYTHONPATH=. python tests/evidence.py
npm run build
```

The SDK conformance driver uses a local test issuer, a real WebSocket and text turns. It does not measure hosted recognition, audio or latency. The optimisation tests include 50 small exhaustive comparisons and 300 seeded queue scenarios. The separate 1,000-shift benchmark runs in pytest and checks the published figures. For browser checks install Playwright and run the following from the project root.

```sh
python -c "from api.index import app; from fastapi.staticfiles import StaticFiles; import uvicorn; app.mount('/',StaticFiles(directory='dist',html=True)); uvicorn.run(app,port=8100)"
# In a second terminal
export CHROMIUM=/path/to/chromium
node tests/browser.cjs
node tests/recovery.cjs
```

Run `node tests/voice.cjs` on the same local setup for the transport test. A simulated WebRTC peer receives the installed client’s messages, plays a synthetic tone and returns a test screen command. It uses simulated media and no hosted API credits.

### Voice reliability and user testing

The initial health check helps label the buttons. Before each Voqalize call, the browser makes a fresh, uncached request to `/api/health` on the same FastAPI application as the voice callback. This gives an idle server time to start before requesting a session. Each health request has a 12-second deadline. A timeout, network failure or transient server error gets one more health check after 400 ms. Cancelling stops the attempt. There are no background keep-alive requests. A successful check confirms the app and its public settings, but a separate worker may handle the WebSocket and the provider still needs to connect.

The voice connection waits for both transport setup and the agent's readiness signal. If setup stalls, select **Switch to text only** or wait for the connection deadline. The desk keeps an unprocessed typed command available for an explicit retry. It never starts another call or replays a command automatically. Network warnings appear when the transport can report call health. The direct text planner can still work when hosting or audio is unavailable.

Run the additional offline checks with `PYTHONPATH=. python tests/test_call_history.py` and `node --experimental-vm-modules --test tests/*.test.mjs`. The latter mocks the SDK callbacks to cover both readiness checkpoints, early disconnects, timeout, cancellation and errors. Run `node tests/voice_preflight.cjs` against the local server above to simulate a sleeping server, refreshed settings, failed discovery and cancellation. The browser transport test also checks the installed SDK and switching to text during a stalled connection. None of these checks measure live speech quality.

For genuine usability feedback, ask independent volunteers to open the public demo and work through a fictional delay in their own words. Keep recording off, do not request real patient details, and avoid concurrent calls on the free plan. If they choose **Evidence → Test a shift**, they can optionally download an anonymous task result. Clearly separate tester observations from automated development checks.

For a live check, see [the hosted call test](https://github.com/deveshreddyp/queue-rescue-ai/actions/workflows/hosted-voice.yml). It drives the public app with a computer-generated spoken command and checks an actual remote audio stream, the simulated schedule, patient context, a second staffing proposal and manual edits. The follow-up turns use the Voqalize text channel. The workflow uses Playwright, eSpeak NG and FFmpeg. It consumes one Voqalize session per execution.

## Credits

Built for Voqalize × OSCode Developers Assemble with AI coding assistance. Uses [Voqalize](https://docs.voqalize.com/), [Pipecat](https://github.com/pipecat-ai/pipecat-client-web), [FastAPI](https://fastapi.tiangolo.com/), [Pydantic](https://docs.pydantic.dev/), [Uvicorn](https://www.uvicorn.org/), [websockets](https://websockets.readthedocs.io/), [Vite](https://vite.dev/), [Lucide](https://lucide.dev/), DM Sans, Noto Sans Telugu, Noto Sans Kannada and Noto Sans Devanagari via [Fontsource](https://fontsource.org/), pytest and Playwright. Upstream projects retain their respective licences.
