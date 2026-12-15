"""Command routing must never turn unknown commands or help into an upload."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from notepic_oss import PROTOCOL_VERSION, __version__
from notepic_oss.cli import main


def invoke(*args, config_home=None, lang="en_US.UTF-8"):
    out, err = io.StringIO(), io.StringIO()
    with tempfile.TemporaryDirectory() as empty, \
            patch.dict(os.environ, {"XDG_CONFIG_HOME": str(config_home or empty), "LANG": lang}, clear=True), \
            redirect_stdout(out), redirect_stderr(err):
        try:
            code = main(list(args))
        except SystemExit as exit:
            code = exit.code
    return code, out.getvalue(), err.getvalue()


class CommandTests(unittest.TestCase):
    def test_no_arguments_and_help_are_offline(self):
        with patch("notepic_oss.config.Config.from_env") as config:
            code, help_text, err = invoke()
            self.assertEqual((code, err), (0, ""))
            self.assertEqual(help_text, invoke("--help")[1])
            self.assertIn("usage: notepic ", help_text)
            self.assertIn("upload (up, u)", help_text)
            self.assertIn("test-connection (test)", help_text)
            self.assertNotIn("--quality", help_text)
            self.assertIn("--quality", invoke("up", "--help")[1])
            self.assertNotIn("--quality", invoke("test", "--help")[1])
            config.assert_not_called()

    def test_help_subcommand_matches_existing_help(self):
        self.assertEqual(invoke("help"), invoke("--help"))
        for topic in ("upload", "up", "u", "test-connection", "test", "config", "help"):
            with self.subTest(topic=topic):
                code, text, err = invoke("help", topic)
                self.assertEqual((code, err), (0, ""))
                self.assertEqual(text, invoke(topic, "--help")[1])

    def test_help_does_not_load_settings_or_run_commands(self):
        with patch("notepic_oss.cli.load_env_file") as load, \
                patch("notepic_oss.commands.connection.run") as probe, \
                patch("notepic_oss.commands.upload.run") as upload:
            for topic in ("test", "u"):
                result = invoke("--env-file", __file__, "help", topic)
                self.assertEqual(result, invoke(topic, "-h"))
            self.assertEqual(invoke("--env-file", "missing.env", "help"), invoke("--help"))
            load.assert_not_called()
            probe.assert_not_called()
            upload.assert_not_called()

    def test_unknown_or_extra_help_topics_are_usage_errors(self):
        for topics in (("upl",), ("upload", "note.md")):
            with self.subTest(topics=topics):
                code, out, err = invoke("help", *topics)
                self.assertEqual((code, out), (2, ""))
                self.assertIn(topics[-1], err)
                self.assertNotIn("Traceback", err)

    def test_version(self):
        for flag in ("-V", "--version"):
            self.assertEqual(invoke(flag), (0, f"notepic {__version__} (protocol {PROTOCOL_VERSION})\n", ""))

    def test_help_language_defaults_to_system_without_writing(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(invoke("config", "get", "language", config_home=folder),
                             (0, "Language: system\nResolved: en (English)\n", ""))
            self.assertIn("usage: notepic", invoke("help", config_home=folder)[1])
            self.assertIn("用法：notepic", invoke("help", "up", config_home=folder, lang="zh_CN.UTF-8")[1])
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_manual_choice_and_restoring_system_across_invocations(self):
        with tempfile.TemporaryDirectory() as folder:
            def cli(*args, lang="zh_CN.UTF-8"):
                return invoke(*args, config_home=folder, lang=lang)

            self.assertEqual(cli("config", "set", "language", "en")[0], 0)
            self.assertIn("usage: notepic", cli("help", "u")[1])
            self.assertEqual(cli("config", "set", "language", "system")[0], 0)
            self.assertEqual(cli("config", "get", "language"),
                             (0, "Language: system\nResolved: zh-CN (简体中文)\n", ""))
            self.assertIn("离线预览", cli("up", "-h")[1])
            self.assertIn("Preview local", cli("help", "upload", lang="en_GB")[1])
            path = Path(folder) / "notepic" / "config.json"
            self.assertEqual(json.loads(path.read_text()), {"language": "system"})

    def test_saved_language_applies_to_help_and_aliases(self):
        with tempfile.TemporaryDirectory() as folder, \
                patch("notepic_oss.config.Config.from_env") as config, \
                patch("notepic_oss.cli.load_env_file") as load:
            def cli(*args):
                return invoke(*args, config_home=folder)

            self.assertEqual(cli("--env-file", __file__, "config", "set", "language", "zh-CN")[0], 0)
            self.assertEqual(cli("config", "get", "language"), (0, "zh-CN\n", ""))
            self.assertEqual(cli(), cli("help"))
            self.assertEqual(cli("help"), cli("--help"))
            self.assertIn("管理 Markdown", cli("help")[1])
            for topic, phrase in (("upload", "上传图片"), ("up", "离线预览"), ("u", "压缩质量"),
                                  ("test", "测试对象"), ("test-connection", "测试对象"),
                                  ("config", "帮助语言"), ("help", "命令名或简写")):
                with self.subTest(topic=topic):
                    result = cli("help", topic)
                    self.assertEqual(result, cli(topic, "-h"))
                    self.assertEqual(result, cli(topic, "--help"))
                    self.assertIn("用法：notepic", result[1])
                    self.assertIn(phrase, result[1])
                    self.assertNotIn("options:", result[1])
            self.assertIn("简体中文", cli("config", "set", "--help")[1])
            self.assertEqual(cli("config", "set", "language", "en")[0], 0)
            self.assertEqual(cli("help"), invoke("help"))
            config.assert_not_called()
            load.assert_not_called()

    def test_language_update_preserves_other_settings_and_rejects_invalid_values(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "notepic" / "config.json"
            path.parent.mkdir()
            path.write_text('{"other": 1}')
            self.assertEqual(invoke("config", "set", "language", "zh-CN", config_home=folder)[0], 0)
            self.assertEqual(invoke("config", "set", "language", "fr", config_home=folder)[0], 2)
            self.assertEqual(json.loads(path.read_text()), {"language": "zh-CN", "other": 1})
            path.write_text("{")
            self.assertEqual(invoke("help", config_home=folder), invoke("help"))
            self.assertEqual(invoke("config", "set", "language", "en", config_home=folder)[0], 1)
            self.assertEqual(path.read_text(), "{")

    @patch("notepic_oss.uploader.OSSUploader.probe")
    def test_invalid_commands_do_not_touch_storage(self, probe):
        for args in (("article.md",), ("upload",), ("upl", "article.md"),
                     ("test", "article.md"), ("test", "--dry-run"),
                     ("test", "--stdout"), ("test", "--quality", "85"),
                     ("up", "article.md", "-i", "--stdout"),
                     ("u", "article.md", "--dry-run", "--stdout"),
                     ("upload", "article.md", "--dry")):
            with self.subTest(args=args):
                self.assertEqual(invoke(*args)[0], 2)
        probe.assert_not_called()

    def test_upload_aliases_and_shared_options_on_either_side(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            note = folder / "article.md"
            note.write_text("![cover](cover.png)")
            (folder / "cover.png").write_bytes(b"abc")
            profile = folder / "s3.env"
            profile.write_text("S3_REGION=us-east-1\nS3_BUCKET=images\n")
            shared = ["--env-file", str(profile), "--backend", "s3", "-Q"]
            options = [str(note), "--dry-run", "--no-compress"]
            expected = "![cover](https://images.s3.us-east-1.amazonaws.com/ba7816bf8f01cfea414140de.png)"
            for verb in ("upload", "up", "u"):
                with self.subTest(verb=verb):
                    self.assertEqual(invoke(*shared, verb, *options), (0, expected, ""))
                    self.assertEqual(invoke(verb, *options, *shared), (0, expected, ""))
            self.assertFalse((folder / "article.oss.md").exists())

    @patch("notepic_oss.uploader.OSSUploader.probe")
    def test_connection_alias_and_explicit_backend_override(self, probe):
        with tempfile.TemporaryDirectory() as tmp:
            profile = Path(tmp) / "oss.env"
            profile.write_text("OSS_ENDPOINT=oss.example.org\nOSS_BUCKET=notes\n"
                               "OSS_ACCESS_KEY_ID=id\nOSS_ACCESS_KEY_SECRET=secret\n")
            for verb in ("test", "test-connection"):
                result = invoke("--backend", "s3", verb, "--backend", "aliyun",
                                "--env-file", str(profile), "-Q")
                self.assertEqual(result, (0, "", ""))
            self.assertEqual(probe.call_count, 2)
