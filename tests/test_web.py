import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from langchain.messages import AIMessage
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel

from app.main import create_app
from app.web import Turn, Sessions


class WebModel(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


class WebChat(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch("app.main.api_key", return_value="test"))
        self.enterContext(patch("app.agents.langchain_.chat_model", return_value=WebModel(
            responses=[AIMessage(content="**你好** <script>bad()</script>")]
        )))
        self.client = self.enterContext(TestClient(
            create_app(Path(tmp)), base_url="http://127.0.0.1", headers={"X-Sakura": "web"}
        ))

    def test_chat_stream_and_history(self):
        client = self.client
        self.assertIn("Sakura", client.get("/").text)
        chat = client.post("/api/chats").json()
        url = "/api/chats/" + chat["id"]
        self.assertEqual(client.post(url + "/stream", json={"message": " "}).status_code, 422)
        result = client.post(url + "/stream", json={"message": "我的问题"})
        self.assertTrue(result.headers["content-type"].startswith("text/event-stream"))
        frames = result.text.strip().split("\n\n")
        self.assertTrue(frames[0].startswith("event: start"))
        self.assertIn("event: delta", result.text)
        self.assertTrue(frames[-1].startswith("event: done"))
        html = json.loads(frames[-1].split("data: ")[1])["html"]
        self.assertIn("<strong>你好</strong>", html)
        self.assertNotIn("<script>", html)
        messages = client.get(url + "/messages").json()
        self.assertEqual([m["role"] for m in messages], ["human", "ai"])
        self.assertEqual(messages[-1]["html"], html)
        self.assertEqual(client.get("/api/chats").json()["chats"][0]["title"], "我的问题")
        client.patch(url, json={"title": "学习"})
        client.patch(url, json={"archived": True})
        saved = client.get("/api/chats").json()["chats"][0]
        self.assertEqual(saved["title"], "学习")
        self.assertTrue(saved["archived"])
        self.assertEqual(client.post(url+"/approvals/expired",json={"allow":True}).status_code,409)

    def test_local_only(self):
        self.assertEqual(self.client.get("/api/chats",headers={"host":"evil.test"}).status_code,400)
        self.assertEqual(self.client.post("/api/chats",headers={"origin":"https://other.test"}).status_code,403)
        self.assertEqual(self.client.post("/api/chats",headers={"x-sakura":""}).status_code,403)
        self.assertEqual(self.client.get("/api/chats/unknown/messages").status_code,404)


class Streaming(unittest.IsolatedAsyncioTestCase):
    async def test_approval_scoped_and_single_use(self):
        turn = Turn()
        pending = asyncio.create_task(turn.ask("shell", {"command": "pwd"}))
        frame = await turn.events.get()
        key = json.loads(frame.split("data: ")[1])["id"]
        self.assertFalse(Turn().resolve(key, True))
        self.assertTrue(turn.resolve(key, False))
        self.assertFalse(turn.resolve(key, True))
        self.assertFalse(await pending)

    async def test_disconnect_cancels_pending_tool(self):
        sessions = Sessions(None, None, "test")
        turn = sessions.active["test"] = Turn()
        async def stream(*args):
            yield "hello"
            await turn.ask("shell", {"command": "pwd"})
        with patch.object(sessions, "get", return_value=object()), \
                patch("app.web.chat.stream_text", stream):
            events = sessions.stream("test", "hello", turn)
            self.assertIn("event: start", await anext(events))
            self.assertIn("event: delta", await anext(events))
            self.assertIn("event: approval", await anext(events))
            await events.aclose()
        self.assertFalse(sessions.active)
        self.assertFalse(turn.pending)
        self.assertTrue(turn.task.cancelled())
