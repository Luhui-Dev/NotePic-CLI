"""Read and update NotePic's local help language."""

from __future__ import annotations

import argparse

from ..help_text import HelpParser
from ..language import resolve_language
from ..preferences import LANGUAGES, set_language


def configure(parser: HelpParser) -> None:
    t = parser.text
    parser.epilog = t("Examples", "示例") + """:
  notepic config get language
  notepic config set language system
  notepic config set language zh-CN
  notepic config set language en"""
    parser.set_defaults(local_command=True, handler=run, current_language=parser.language)
    actions = parser.add_subparsers(title=t("actions", "操作"), dest="action", required=True)
    get = actions.add_parser("get", help=t("Show the setting and detected language.", "查看设置和识别结果。"))
    change = actions.add_parser("set", help=t("Save a setting for this user.", "为当前用户保存设置。"))
    for action in (get, change):
        action.add_argument("key", choices=["language"], metavar="language",
                            help=t("Help language (default: system).", "帮助语言，默认跟随系统（system）。"))
    change.add_argument("value", choices=LANGUAGES,
                        help=t("Automatic (system), English (en) or Simplified Chinese (zh-CN).",
                               "跟随系统（system）、英文（en）或简体中文（zh-CN）。"))


def _show_system(language: str) -> None:
    name = "简体中文" if language == "zh-CN" else "English"
    print(f"Language: system\nResolved: {language} ({name})")


def run(args: argparse.Namespace) -> int:
    if args.action == "get":
        if args.language_preference == "system":
            _show_system(args.current_language)
        else:
            print(args.language_preference)
    else:
        set_language(args.value)
        if not args.quiet and args.value == "system":
            _show_system(resolve_language("system"))
        elif not args.quiet:
            print("帮助语言已设为简体中文。" if args.value == "zh-CN" else "Help language set to English.")
    return 0
