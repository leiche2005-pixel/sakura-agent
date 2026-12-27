import io
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from langchain.messages import AIMessage

from app.agents import langchain_ as chat
from app.agents.settings import ROOT
from app.main import create_app
from test_features import ScriptedModel


def skill(name="study"):
    return {"kind": "skill", "name": name, "content": (
        f"---\nname: {name}\ndescription: 整理学习计划\n---\n\n请按周整理。"
    )}


class EditorTests(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.data = Path(tmp)
        self.root = self.data / "resources"
        shutil.copytree(ROOT / "app/resources", self.root)
        self.client = self.enterContext(TestClient(
            create_app(self.data, self.root), base_url="http://localhost",
            headers={"X-Sakura": "web"},
        ))

    def test_checks_and_conflict(self):
        api = "/api/editor"
        items = self.client.get(api).json()
        self.assertTrue(all(not s["errors"] for s in items["skills"]))
        name = "test-skill"
        doc = skill(name)
        for invalid in ["invalid", "name: bad", "description: [", "name: x\nname: y"]:
            draft = {**doc, "content": f"---\n{invalid}\n---\n\n"}
            self.assertTrue(self.client.post(api+"/check", json=draft).json()["errors"])
            self.assertEqual(self.client.put(api, json=draft).status_code, 422)
        self.assertFalse((self.root/"skills"/name).exists())
        saved = self.client.put(api, json=doc).json()
        self.assertTrue(saved["revision"])
        self.assertEqual(self.client.put(api, json=doc).status_code, 409)
        dest = self.root/"skills"/name/"SKILL.md"
        dest.write_text("external change")
        doc.update(revision=saved["revision"], content=doc["content"]+"new")
        self.assertEqual(self.client.put(api, json=doc).status_code, 409)
        self.assertEqual(dest.read_text(), "external change")

    def test_rules_and_previous(self):
        api = "/api/editor"
        old = self.client.get(api).json()["rules"]
        draft = {"kind":"rules", "revision":old["revision"], "content":"# 新指令\n\n简洁回答。\n"}
        self.assertEqual(self.client.put(api,json=draft).status_code, 200)
        self.assertEqual(self.client.post(api+"/previous",json=draft).json()["content"],old["content"])
        self.assertEqual((self.root/"AGENTS.md").read_text(),draft["content"])

    def test_resource_boundaries(self):
        (self.root/"skills"/"linked").symlink_to(self.data, target_is_directory=True)
        for name in ["../escape", "linked", "bad--name", "Z"]:
            self.assertGreaterEqual(self.client.put("/api/editor",json=skill(name)).status_code,400)
        self.assertFalse((self.data/"SKILL.md").exists())
        self.assertFalse((self.root/"escape").exists())
        self.assertEqual(self.client.put("/api/editor",json=skill(),
                         headers={"origin":"https://other.test"}).status_code,403)


class LiveConfigTests(unittest.IsolatedAsyncioTestCase):
    async def test_cached_thread_picks_up_rules_and_skills(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        root = Path(tmp)
        resources = root/"app/resources"
        shutil.copytree(ROOT/"app/resources",resources)
        fake = ScriptedModel(responses=[AIMessage(content="ok")])
        async with chat.open_memory(root/"db") as saver:
            shell = await chat.ChatShell.open(saver, "demo", root/"workspace")
            try:
                with patch.object(chat, "chat_model", return_value=fake), \
                        patch("app.agents.deep_agent.ROOT", root), redirect_stdout(io.StringIO()):
                    agent = chat.build_agent("test", saver, shell, root/"notes")
                    await chat.reply(agent,"first","demo","test")
                    (resources/"AGENTS.md").write_text("# 新的工作准则")
                    folder = resources/"skills/test-skill"
                    folder.mkdir()
                    (folder/"SKILL.md").write_text(skill("test-skill")["content"])
                    await chat.reply(agent,"second","demo","test")
                    self.assertIn("新的工作准则",fake._prompts[-1])
                    self.assertNotIn("Sakura 的工作规则",fake._prompts[-1])
                    self.assertIn("整理学习计划",fake._prompts[-1])
                    self.assertNotIn("整理学习计划",fake._prompts[0])
            finally:
                shell.close()
