"""QueueRescue simulator API and the authenticated Voqalize callback."""
import os
import contextlib
from fastapi import FastAPI, Response, WebSocket, WebSocketDisconnect
from pydantic import ValidationError
from voqalize.sdk import (Brain, Action, AppEvent, AppEvents, SpeechChunk, SpeechEnd,
                           SpeechStart, SessionRejected, run_session)
from rescue.commands import Request, Language, GREET, interpret
from rescue.planner import Scenario, LANGS, report, return_window, cover_offer, alternatives

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


class ShowPlan(Action):
    scenario: Scenario
    action: str
    text: str
    patient: int | None
    revision: int


class DeskChanged(AppEvent):
    focus: int | None = None
    scenario: Scenario
    revision: int


events = AppEvents(DeskChanged)


class RescueBrain(Brain):
    async def on_session_start(self, session):
        try:
            self.req=Request(scenario=session.init.get("scenario",{}),lang=session.init.get('lang','en'),focus=session.init.get('focus'))
        except ValidationError:
            self.req=Request()
        self.revision=0

    async def greet(self,session):
        return GREET[LANGS.index(self.req.lang)]

    async def on_rtvi(self,session,msg):
        event=events.parse(msg)
        if isinstance(event,DeskChanged) and event.revision>=self.revision:
            self.req.scenario=event.scenario
            self.req.focus=event.focus if event.focus and 1<=event.focus<=18 else None
            self.revision=event.revision

    async def on_user_message(self,session,msg):
        self.req.command=msg.text if len(msg.text)<=280 else "help"
        result=interpret(self.req)
        self.req.scenario=Scenario(**result['scenario'])
        self.req.focus=result["patient"]
        session.dispatch(ShowPlan(**result,revision=self.revision))
        yield SpeechStart()
        yield SpeechChunk(result["text"])
        yield SpeechEnd()


class Channel:
    def __init__(self,ws):
        self.ws=ws

    async def send(self,data):
        await self.ws.send_bytes(data)

    async def recv(self):
        return await self.ws.receive_bytes()


@app.websocket('/api/voice')
async def voice(ws:WebSocket,session_id:str):
    await ws.accept()
    agent=os.getenv('VOQALIZE_AGENT_ID')
    if not agent or not ws.headers.get("authorization"):
        await ws.close(code=4000)
        return
    try:
        await run_session(Channel(ws),brain=RescueBrain,session_id=session_id,
                          token=ws.headers.get("authorization"),expect_agent=agent)
    except SessionRejected:
        await ws.close(code=4000)
    except WebSocketDisconnect:
        pass
    except Exception:
        with contextlib.suppress(Exception):
            await ws.close(code=1011)


@app.get('/api/health')
async def health(response: Response):
    # Reach the running callback application even after an idle browser session.
    response.headers['Cache-Control']='private, no-store, max-age=0'
    key=os.getenv('VOQALIZE_PUBLIC_KEY','')
    agent=os.getenv('VOQALIZE_AGENT_ID','')
    return dict(status='ok',synthetic=True,voice=dict(agent=agent,key=key)
                if key.startswith("pk_live_") and agent and not agent.startswith('sk_') else None)


@app.post('/api/plan')
def plan(req:Request):
    result=interpret(req)
    state=Scenario(**result['scenario'])
    plans=report(state)
    return dict(**result,plans=plans,window=return_window(state),
                offer=cover_offer(state,plans[state.plan]),alternate=alternatives(state))

