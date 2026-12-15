"""Language resolution is independent of the host running the tests."""

import os
import subprocess
import unittest
from unittest.mock import patch

from notepic_oss.language import resolve_language


class LanguageTests(unittest.TestCase):
    @patch("notepic_oss.language._platform_locale", side_effect=AssertionError)
    def test_explicit_preferences_always_win(self, detect):
        with patch.dict(os.environ, {"LC_ALL": "zh_CN"}, clear=True):
            self.assertEqual(resolve_language("en"), "en")
        with patch.dict(os.environ, {"LC_ALL": "en_US"}, clear=True):
            self.assertEqual(resolve_language("zh-CN"), "zh-CN")
        detect.assert_not_called()

    @patch("notepic_oss.language._platform_locale", side_effect=AssertionError)
    def test_locale_priority(self, detect):
        for env, expected in [
            (dict(LC_ALL="en_US", LC_MESSAGES="zh_CN"), "en"),
            (dict(LC_ALL="C.UTF-8", LC_MESSAGES="zh_CN", LANG="en"), "zh-CN"),
            (dict(LC_MESSAGES="en_GB", LANGUAGE="zh_CN"), "en"),
            (dict(LANGUAGE="C:zh_CN:en", LANG="en_US"), "zh-CN"),
            (dict(LANGUAGE="de:zh_CN", LANG="zh_CN"), "en"),
        ]:
            with self.subTest(env=env), patch.dict(os.environ, env, clear=True):
                self.assertEqual(resolve_language("system"), expected)
        detect.assert_not_called()

    def test_locale_variants(self):
        for tag in ("zh_CN.UTF-8", "zh-Hans-US", "zh_Hans_SG", "zh-SG", "zh", "zh_CHS"):
            with self.subTest(tag=tag), patch.dict(os.environ, {"LANG": tag}, clear=True):
                self.assertEqual(resolve_language("system"), "zh-CN")
        for tag in ("en", "en_US.UTF-8", "zh-Hant-CN", "zh_TW", "zh-HK", "fr_FR"):
            with self.subTest(tag=tag), patch.dict(os.environ, {"LANG": tag}, clear=True):
                self.assertEqual(resolve_language("system"), "en")

    @patch.dict(os.environ, {"LC_ALL": "C.UTF-8", "LANG": "POSIX"}, clear=True)
    @patch("sys.platform", "darwin")
    @patch("subprocess.run")
    def test_mac_uses_first_ui_language_and_rechecks_it(self, run):
        run.return_value.stdout = '(\n    "zh-Hans-US",\n    "en-US"\n)'
        self.assertEqual(resolve_language("system"), "zh-CN")
        run.return_value.stdout = '(\n    "en-US",\n    "zh-Hans-US"\n)'
        self.assertEqual(resolve_language("system"), "en")

    @patch.dict(os.environ, {}, clear=True)
    @patch("sys.platform", "win32")
    @patch("ctypes.windll", create=True)
    def test_windows_user_interface_language(self, windll):
        windll.kernel32.GetUserDefaultUILanguage.return_value = 0x0804
        self.assertEqual(resolve_language("system"), "zh-CN")
        windll.kernel32.GetUserDefaultUILanguage.return_value = 0x0409
        self.assertEqual(resolve_language("system"), "en")

    @patch.dict(os.environ, {"LANG": "C"}, clear=True)
    @patch("sys.platform", "linux")
    @patch("locale.getlocale", return_value=("zh_CN", "UTF-8"))
    def test_linux_locale(self, getlocale):
        self.assertEqual(resolve_language("system"), "zh-CN")

    @patch.dict(os.environ, {}, clear=True)
    @patch("sys.platform", "darwin")
    @patch("subprocess.run", side_effect=subprocess.TimeoutExpired("defaults", 1))
    @patch("locale.getlocale", side_effect=ValueError)
    def test_missing_platform_language_falls_back_to_english(self, getlocale, run):
        self.assertEqual(resolve_language("system"), "en")
