"""Offline integration tests using a disposable fork and a local bare remote."""
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import radeon_sync as sync
from radeon_sync import git, plan


class SyncTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        cwd = os.getcwd()
        self.addCleanup(os.chdir, cwd)
        os.chdir(temp.name)
        self.enterContext(patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": "", "GITHUB_OUTPUT": "output",
                                                  "GIT_CONFIG_COUNT": "0", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        git("init", "--quiet", "-b", "dev")
        git("config", "user.name", "Fixture")
        git("config", "user.email", "fixture@example.invalid")
        git("config", "core.autocrlf", "false")
        self.old = self.change("engine", "old")
        git("switch", "--quiet", "-c", sync.MAIN)
        self.head = self.change(sync.PIN, json.dumps({"tag": "v0.7.5", "commit": self.old}))
        git("switch", "--quiet", "dev")
        self.new = self.change("native/ba-cycles-worker/main.cpp", "new")
        git("switch", "--quiet", sync.MAIN)
        self.tag = "v0.8.0"

    def change(self, name, value):
        path = Path(name)
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(value, encoding="utf-8")
        git("add", "--", name)
        git("commit", "-q", "-m", "test")
        return git("rev-parse", "HEAD")

    def test_noop_and_preview_do_not_change_checkout(self):
        self.assertIsNone(plan("v0.7.5", self.old))
        self.assertIsNone(plan("dev", self.new, True))
        self.assertEqual(git("rev-parse", "HEAD"), self.head)
        self.assertEqual(git("status", "--porcelain"), "")

    def test_rejects_retags_downgrades_and_unstable_tags(self):
        for tag in ["v0.7.5", "v0.7.4", "v0.8.0-rc.1", "v01.0.0", "dev"]:
            with self.assertRaises(SystemExit):
                plan(tag, self.new)
        self.assertGreater(sync.number("v0.10.0"), sync.number("v0.9.9"))

    def test_conflicting_merge(self):
        self.change("native/ba-cycles-worker/main.cpp", "fork")
        with self.assertRaisesRegex(SystemExit, "Merge conflict"):
            plan(self.tag, self.new)
        self.assertEqual(git("status", "--porcelain"), "")

    def test_workflow_changes_require_review(self):
        git("switch", "--quiet", "dev")
        upstream = self.change(".github/workflows/release.yml", "changed")
        git("switch", "--quiet", sync.MAIN)
        with self.assertRaisesRegex(SystemExit, "manual integration"):
            plan(self.tag, upstream)
        self.assertIsNone(plan("dev", upstream, True))
        self.assertEqual(git("rev-parse", "HEAD"), self.head)

    def test_draft_retry_and_deduplication(self):
        git("init", "--bare", "--quiet", "remote.git")
        git("remote", "add", "origin", str(Path("remote.git").resolve()))
        os.environ.update(GITHUB_REPOSITORY=sync.FORK, GITHUB_REF="refs/heads/main", GITHUB_SHA=self.head)
        result = plan(self.tag, self.new)
        self.assertIn("ba-cycles-worker", result[2])
        self.assertEqual(json.loads(git("show", f"{result[1]}:{sync.PIN}")),
                         {"tag": self.tag, "commit": self.new})
        self.assertEqual(git("diff", "--cached"), "")
        with patch.dict(os.environ, GITHUB_REF="refs/heads/dev"), patch.object(sync, "api") as api:
            with self.assertRaisesRegex(SystemExit, "default workflow"):
                sync.propose(self.tag, self.new, *result)
            api.assert_not_called()
        commands = []
        bodies = []

        def dispatch(*args, **kwargs):
            if args[0] == "git":
                return original(*args, **kwargs)
            commands.append(args)
            bodies.append(kwargs["input"])
            return "https://example.invalid/draft"

        original = sync.run
        with patch.object(sync, "run", dispatch), patch.object(sync, "api", side_effect=[
            [], {"sha": self.head}, [], {"sha": self.head}, [{"state": "closed", "number": 1}]
        ]):
            for _ in range(3):
                sync.propose(self.tag, self.new, *result)
        self.assertEqual(len(commands), 2)
        for command, body in zip(commands, bodies, strict=True):
            self.assertIn("--draft", command)
            self.assertEqual(command[command.index("--base") + 1], "main")
            self.assertIn("https://github.com/wink-/baku/blob/main/MAINTENANCE.md", body)
        shas = Path("output").read_text().splitlines()
        self.assertEqual(shas[0], shas[1])
        candidate = shas[0].split("=")[1]
        self.assertEqual(git("show", "-s", "--format=%P", candidate), f"{self.head} {self.new}")
        self.assertEqual(git("rev-parse", "HEAD"), self.head)


if __name__ == "__main__":
    unittest.main()
