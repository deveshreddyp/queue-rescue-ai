"""Offline check of the published health and voice routes with the official SDK."""
import asyncio
from functools import partial

from fastapi.testclient import TestClient
from voqalize.conformance import VoqalizeDriver, generate_keypair, mint_voqalize_token

from api import index


class ASGISocket:
    """Adapt a connected in-process Starlette socket to the SDK driver."""

    def __init__(self, ws):
        self.ws = ws

    async def connect(self):
        pass  # TestClient owns the connection and its lifetime.

    async def send_payload(self, data):
        await asyncio.to_thread(self.ws.send_bytes, data)

    async def recv_payload(self):
        return await asyncio.to_thread(self.ws.receive_bytes)

    async def close(self):
        pass


def test_health_to_authenticated_voice_plan(monkeypatch):
    keys = generate_keypair()
    monkeypatch.setenv("VOQALIZE_AGENT_ID", "agent_local")
    monkeypatch.setenv("VOQALIZE_PUBLIC_KEY", "pk_live_local")
    # Only replace the issuer key. The real callback must verify the signed
    # token, match both agent and session, and send binary SDK messages.
    monkeypatch.setattr(index, "run_session", partial(index.run_session, public_keys=keys.public_pem))

    async def exercise():
        with TestClient(index.app) as client:
            health = client.get("/api/health")
            assert health.status_code == 200
            assert "no-store" in health.headers["cache-control"]
            voice = health.json()["voice"]
            assert voice == {"agent": "agent_local", "key": "pk_live_local"}
            session_id = "offline-session"
            token = mint_voqalize_token(private_key_pem=keys.private_pem, session_id=session_id,
                                         agent_id=voice["agent"])
            headers = {"Authorization": f"Bearer {token}"}
            with client.websocket_connect(f"/api/voice?session_id={session_id}", headers=headers) as ws:
                driver = VoqalizeDriver(ASGISocket(ws), session_id=session_id, default_timeout=5)
                await driver.open()
                try:
                    await driver.start_session(init={"lang": "en"})
                    reply = await driver.user_says("Doctor is delayed by two hours")
                    assert reply.completed and "120" in reply.text
                    plan = (await driver.collect_ui_commands(min_count=1))[0]
                    assert plan["command"] == "show_plan"
                    assert plan["payload"]["scenario"]["delay"] == 120
                    assert not driver.errors
                finally:
                    await driver.aclose()

    asyncio.run(exercise())
