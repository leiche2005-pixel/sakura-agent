import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from langchain.messages import AIMessage
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel

from app.agents import langchain_ as chat


class TestModel(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


class ChatTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name).resolve()
        self.db = self.path / "test.db"
        self.workspace = self.path / "folder with spaces"

    async def run_chat(self, commands, accepted=True):
        messages = []
        for i, command in enumerate(commands):
            messages.extend([
                AIMessage(content="", tool_calls=[{
                    "name": "shell", "args": {"command": command}, "id": f"call-{i}",
                }]),
                AIMessage(content="done"),
            ])
        fake = TestModel(responses=messages)
        async with chat.open_memory(self.db) as saver:
            shell = await chat.ChatShell.open(saver, "test", self.workspace)
            try:
                with patch.object(chat, "chat_model", return_value=fake) as model, \
                        patch("app.agents.shell.confirm", return_value=accepted):
                    agent = chat.build_agent("first", saver, shell, self.path / "notes")
                    for i in range(len(commands)):
                        with redirect_stdout(io.StringIO()) as output:
                            await chat.reply(agent, "test", "test", f"model-{i}")
                        self.assertEqual(output.getvalue(), "AI: done\n")
                        model.assert_called_with(f"model-{i}")
                    state = await agent.aget_state({"configurable": {"thread_id": "test"}})
                    return [msg for msg in state.values["messages"] if msg.type == "tool"]
            finally:
                shell.close()

    async def test_session_and_reopen(self):
        logs = await self.run_chat([
            "mkdir 'child dir' && cd 'child dir' && export DEMO=hello && echo saved > note",
            'echo "$DEMO" && cat note',
        ])
        self.assertEqual(logs[-1].content.strip(), "hello\nsaved")
        logs = await self.run_chat(['echo "$DEMO" && cat note'])
        self.assertEqual(len(logs), 3)
        self.assertEqual(logs[-1].content.strip(), "saved")

    async def test_rejected_command(self):
        logs = await self.run_chat(["touch denied"], accepted=False)
        self.assertEqual(logs[0].status, "error")
        self.assertFalse((self.workspace / "denied").exists())
