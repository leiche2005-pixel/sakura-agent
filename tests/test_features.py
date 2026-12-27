import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from langchain.messages import AIMessage
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from pydantic import PrivateAttr

from app.agents import langchain_ as chat
from app.agents.tools.deepseek_search import fetch_url


class ScriptedModel(FakeMessagesListChatModel):
    _prompts: list = PrivateAttr(default_factory=list)

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, *args, **kwargs):
        self._prompts.append(messages[0].text)
        return super()._generate(messages, *args, **kwargs)


class Features(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.root / "agent.db"

    async def run_turn(self, thread, *calls, allowed=True):
        script = []
        for i, (name, args) in enumerate(calls):
            script.append(AIMessage(content="", tool_calls=[
                {"name": name, "args": args, "id": f"call-{i}"},
            ]))
            if name == "task":
                script.append(AIMessage(content="delegate response"))
        script.append(AIMessage(content="finished"))
        model = ScriptedModel(responses=script)
        async with chat.open_memory(self.db) as saver:
            shell = await chat.ChatShell.open(saver, thread, self.root / thread)
            try:
                with patch.object(chat, "chat_model", return_value=model), \
                        patch("app.agents.approval.approve", return_value=allowed):
                    agent = chat.build_agent("test", saver, shell, self.root / "notes")
                    with redirect_stdout(io.StringIO()) as out:
                        await chat.reply(agent, "test", thread, "test")
                    self.assertEqual(out.getvalue(), "AI: finished\n")
                    state = await agent.aget_state({"configurable": {"thread_id": thread}})
                    self.prompts = model._prompts
                    return [m for m in state.values["messages"] if m.type == "tool"]
            finally:
                shell.close()

    async def test_shared_notes_and_preferences(self):
        await self.run_turn("one",
            ("save_note", {"title": "计划", "content": "学习"}),
            ("save_note", {"title": "计划", "content": "练习", "mode": "append"}),
            ("remember_preference", {"name": "风格", "value": "优先用表格"}))
        logs = await self.run_turn("two",
            ("read_note", {"title": "计划"}),
            ("forget_preference", {"name": "风格"}))
        self.assertEqual(logs[0].text, "学习\n练习\n")
        self.assertIn("优先用表格", self.prompts[0])
        await self.run_turn("one")
        self.assertNotIn("优先用表格", self.prompts[0])

    async def test_approval_and_workspace(self):
        path = "/workspace/trial.md"
        await self.run_turn("one", ("write_file", {"file_path": path, "content": "start"}),
            ("edit_file", {"file_path": path, "old_string": "start", "new_string": "end"}))
        real = self.root / "one" / "trial.md"
        self.assertEqual(real.read_text(), "end")
        logs = await self.run_turn("two", ("read_file", {"file_path": path}))
        self.assertNotIn("end", logs[-1].text)
        await self.run_turn("one", ("delete", {"file_path": path}),
            ("save_note", {"title": "skipped", "content": "ignore"}),
            ("remember_preference", {"name": "avoid", "value": "ignored"}), allowed=False)
        self.assertTrue(real.exists())
        self.assertFalse((self.root / "notes/skipped.md").exists())
        async with chat.open_memory(self.db) as saver:
            self.assertEqual(await chat.preferences(saver), {})
        await self.run_turn("one", ("delete", {"file_path": path}))
        self.assertFalse(real.exists())

    async def test_skills_and_delegates(self):
        logs = await self.run_turn("one",
            ("read_file", {"file_path": "/resources/skills/web-research/SKILL.md"}),
            ("task", {"description": "查找来源", "subagent_type": "researcher"}),
            ("task", {"description": "润色", "subagent_type": "writer"}))
        for name in ["web-research", "drafting", "markdown-notes", "Sakura 的工作规则"]:
            self.assertIn(name, self.prompts[0])
        self.assertIn("next_offset", logs[0].text)
        self.assertEqual([m.text for m in logs[1:]], ["delegate response"] * 2)

    async def test_cli_switch(self):
        inputs = ["第一句", "/new notes", "/history", "/switch test", "/history", "exit"]
        model = ScriptedModel(responses=[AIMessage(content="回复")])
        async with chat.open_memory(self.db) as saver:
            with patch.object(chat, "chat_model", return_value=model), \
                    patch("builtins.input", side_effect=inputs), redirect_stdout(io.StringIO()) as out:
                await chat.chat_loop(saver, "test", "model", self.root)
            self.assertIn("暂无对话", out.getvalue())
            self.assertIn("第一句", out.getvalue())
            self.assertEqual(set(await chat.chat_names(saver)), {"test", "notes"})

    async def test_web_pagination(self):
        with patch("app.agents.tools.deepseek_search.request_tool",
                   return_value={"content": "a" * 12000 + "more"}) as request:
            await fetch_url.ainvoke({"url": "http://127.0.0.1"})
            request.assert_not_called()
            args = {"url": "https://example.com"}
            first = await fetch_url.ainvoke(args)
            last = await fetch_url.ainvoke({**args, "offset": first["next_offset"]})
            self.assertEqual(last["content"], "more")

    async def test_note_boundaries(self):
        logs = await self.run_turn("one",
            ("save_note", {"title": "../outside", "content": "bad"}),
            ("save_note", {"title": "memo", "content": "keep"}),
            ("save_note", {"title": "memo", "content": "overwrite"}),
            ("list_notes", {"keyword": "keep"}))
        self.assertFalse((self.root / "outside.md").exists())
        self.assertEqual((self.root / "notes/memo.md").read_text(), "keep\n")
        self.assertIn("memo.md", logs[-1].text)

    async def test_readonly_delegate(self):
        delegate = AIMessage(content="", tool_calls=[{
            "name": "task", "id": "ask",
            "args": {"subagent_type": "writer", "description": "draft"},
        }])
        write = AIMessage(content="", tool_calls=[{
            "name": "write_file", "id": "write",
            "args": {"file_path": "/workspace/no.md", "content": "bad"},
        }])
        model = ScriptedModel(responses=[
            delegate, write, AIMessage(content="draft"), AIMessage(content="done"),
        ])
        async with chat.open_memory(self.db) as saver:
            shell = await chat.ChatShell.open(saver, "test", self.root / "work")
            try:
                with patch.object(chat, "chat_model", return_value=model), \
                        patch("app.agents.approval.approve", return_value=True), \
                        redirect_stdout(io.StringIO()):
                    agent = chat.build_agent("test", saver, shell, self.root / "notes")
                    await chat.reply(agent, "test", "test", "test")
                self.assertEqual(len(model._prompts), 4)
                self.assertFalse((self.root / "work/no.md").exists())
            finally:
                shell.close()
