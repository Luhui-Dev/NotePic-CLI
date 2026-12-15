"""NotePic command routing and shared options."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import PROTOCOL_VERSION, __version__
from .commands import connection, preferences, upload
from .config import S3_PRESETS, load_env_file
from .help_text import HelpParser
from .language import resolve_language
from .preferences import language_preference


def _common_options(parser: HelpParser, *, inherited: bool = False) -> None:
    # Subcommand defaults must not overwrite options supplied before the verb.
    t = parser.text
    group = parser.add_argument_group(t("shared options", "通用选项"))
    group.add_argument(
        "--env-file", type=Path, metavar=t("PATH", "路径"),
        default=argparse.SUPPRESS if inherited else None,
        help=t("Load settings from a file. Existing environment variables take priority.",
               "从文件加载配置，已有环境变量优先。"),
    )
    group.add_argument(
        "--backend", choices=("s3", "aliyun"),
        default=argparse.SUPPRESS if inherited else None,
        help=t("Use s3 for new setups. The aliyun backend supports legacy OSS configurations. S3_PROVIDER choices: ",
               "新配置推荐 s3，aliyun 用于兼容旧版 OSS 配置。S3_PROVIDER 可选 ")
             + ", ".join(S3_PRESETS),
    )
    group.add_argument(
        "-Q", "--quiet", action="store_true",
        default=argparse.SUPPRESS if inherited else False,
        help=t("Suppress progress and status messages.", "隐藏进度和状态信息。"),
    )


def build_parser(language: str = "en") -> HelpParser:
    parser = HelpParser(prog="notepic", language=language)
    t = parser.text
    parser.description = t("Manage images in Markdown, MDX and HTML documents.",
                           "管理 Markdown、MDX 和 HTML 文档中的图片。")
    parser.epilog = t("examples", "示例") + """:
  notepic upload article.md --env-file .env
  notepic up article.md --dry-run --env-file .env
  notepic test --backend s3 --env-file .env

""" + t("Use 'notepic help COMMAND' for details. For Simplified Chinese, run:\n"
        "  notepic config set language zh-CN",
        "使用 notepic help <命令> 查看详细帮助。切换回英文请运行\n"
        "  notepic config set language en")
    parser.add_argument(
        "-V", "--version", action="version",
        help=t("Show the application and protocol versions.", "显示应用版本和协议版本。"),
        version=f"%(prog)s {__version__} (protocol {PROTOCOL_VERSION})",
    )
    commands = parser.add_subparsers(title=t("commands", "命令"), metavar=t("COMMAND", "命令"), required=True)
    _common_options(parser)

    def storage_command(name: str, aliases: list[str], description: str) -> HelpParser:
        child = commands.add_parser(name, aliases=aliases, help=description, description=description)
        _common_options(child, inherited=True)
        return child

    upload.configure(storage_command(
        "upload", ["up", "u"],
        t("Upload images and rewrite the document's image links.", "上传图片并改写文档中的图片链接。"),
    ))
    connection.configure(storage_command(
        "test-connection", ["test"],
        t("Write, check and delete a 1-byte test object in the bucket.",
          "在存储桶中写入、检查并删除 1 字节的测试对象。"),
    ))
    preferences.configure(commands.add_parser(
        "config", help=t("Get or set the help language.", "查看或设置帮助语言。"),
        description=t("Help follows your system by default. Set en or zh-CN to override it.",
                      "帮助语言默认跟随系统。可指定英文（en）或简体中文（zh-CN）。"),
    ))
    help_command = commands.add_parser(
        "help", help=t("Show general help or help for a command or alias.", "查看全局帮助或指定命令的帮助。"),
        description=t("Show help without running the command or loading storage settings.",
                      "仅显示帮助，不执行命令，也不加载存储配置。"),
        epilog=t("Examples", "示例") + ": notepic help upload, notepic help up, notepic help test",
    )
    # argparse registers each alias against its canonical parser in this live mapping.
    help_command.add_argument(
        "topic", nargs="?", metavar=t("COMMAND", "命令"), choices=commands.choices,
        help=t("Command name or alias. Omit to list all commands.", "命令名或简写。省略时列出全部命令。"),
    )
    help_command.set_defaults(help_topics=commands.choices)
    return parser


def main(argv: list[str] | None = None) -> int:
    preference = language_preference()
    parser = build_parser(resolve_language(preference))
    parser.set_defaults(language_preference=preference)
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        parser.print_help()
        return 0
    args = parser.parse_args(argv)
    if hasattr(args, "help_topics"):
        args.help_topics.get(args.topic, parser).print_help()
        return 0
    try:
        if args.env_file is not None and not getattr(args, "local_command", False):
            if not args.env_file.is_file():
                print(f"Error: environment file not found: {args.env_file}", file=sys.stderr)
                return 1
            loaded = load_env_file(args.env_file)
            if not args.quiet:
                print(f"Loaded {loaded} environment variables from {args.env_file}", file=sys.stderr)
        return args.handler(args)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
