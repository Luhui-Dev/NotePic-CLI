"""Localize argparse's help layout and command descriptions per invocation."""

from __future__ import annotations

import argparse
from functools import partial


class ChineseHelpFormatter(argparse.RawDescriptionHelpFormatter):
    def add_usage(self, usage, actions, groups, prefix=None):
        super().add_usage(usage, actions, groups, "用法：" if prefix is None else prefix)

    def start_section(self, heading):
        titles = {
            "positional arguments": "位置参数",
            "optional arguments": "选项",  # Python 3.9
            "options": "选项",
        }
        super().start_section(titles.get(heading, heading))


class HelpParser(argparse.ArgumentParser):
    def __init__(self, *args, language: str = "en", **kwargs):
        self.language = language
        formatter = ChineseHelpFormatter if language == "zh-CN" else argparse.RawDescriptionHelpFormatter
        super().__init__(*args, **kwargs, allow_abbrev=False, add_help=False, formatter_class=formatter)
        self.add_argument("-h", "--help", action="help",
                          help=self.text("Show this help message and exit.", "显示帮助并退出。"))

    def text(self, english: str, chinese: str) -> str:
        return chinese if self.language == "zh-CN" else english

    def add_subparsers(self, **kwargs):
        # All commands, including nested ones, inherit the same language.
        return super().add_subparsers(parser_class=partial(type(self), language=self.language), **kwargs)
