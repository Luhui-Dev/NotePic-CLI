"""Upload images referenced by a document and rewrite successful references."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ..config import Config
from ..help_text import HelpParser

_MARKDOWN_SUFFIXES = {".md", ".mdx", ".markdown"}
_HTML_SUFFIXES = {".html", ".htm"}


def configure(parser: HelpParser) -> None:
    t = parser.text
    parser.set_defaults(handler=run)
    parser.add_argument(
        "input", type=Path, metavar=t("DOCUMENT", "文档"),
        help=t("Path to a Markdown, MDX or HTML document.", "Markdown、MDX 或 HTML 文档路径。"),
    )
    output = parser.add_mutually_exclusive_group()
    output.add_argument(
        "-o", "--output",
        metavar=t("OUTPUT", "输出路径"),
        help=t("Output path. Defaults to <input>.oss<ext>.", "指定输出路径，默认在扩展名前加 .oss。"),
    )
    output.add_argument(
        "-i", "--in-place",
        action="store_true",
        help=t("Overwrite the original file in place.", "直接覆盖原文档。"),
    )
    output.add_argument(
        "--stdout",
        action="store_true",
        help=t("Upload images and print the rewritten document instead of writing a file.",
               "上传图片，将改写后的文档输出到终端，不写入文件。"),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help=t("Preview local image URLs on stdout. No network or file writes. "
               "Remote images stay unchanged even with --process-remote.",
               "离线预览本地图片链接，保留外链，不写文件。"),
    )
    parser.add_argument(
        "--no-compress",
        action="store_true",
        help=t("Skip the image compression step.", "跳过图片压缩。"),
    )
    parser.add_argument(
        "-q", "--quality",
        type=int, default=85, metavar="N",
        help=t("JPEG / WebP / PNG quality, 1–100 (default: 85). "
               "100 keeps PNGs lossless. Below 100, PNGs are quantized to 256 colors.",
               "压缩质量 1–100，默认 85。PNG 在 100 时无损，低于 100 时尝试量化为 256 色。"),
    )
    parser.add_argument(
        "--process-remote",
        action="store_true",
        help=t("Also re-upload images already hosted at remote URLs.", "同时下载外链图片并上传到目标存储桶。"),
    )
    parser.add_argument(
        "--no-obsidian",
        action="store_true",
        help=t("Disable parsing of Obsidian wikilink image syntax (![[image.png]]).",
               "跳过 Obsidian 图片嵌入语法，如 ![[image.png]]。"),
    )
    parser.add_argument(
        "--obsidian-vault",
        type=Path,
        default=None,
        metavar=t("PATH", "路径"),
        help=t(
            "Explicit Obsidian vault root used to resolve ![[filename]] when the "
            "file is not next to the note. Skips auto-detection of .obsidian/.",
            "指定 Obsidian 库根目录以查找附件，跳过 .obsidian/ 自动检测。",
        ),
    )


def run(args: argparse.Namespace) -> int:
    from ..processor import HtmlProcessor, MarkdownProcessor
    from ..uploader import OSSUploader

    if args.dry_run and args.stdout:
        print("Error: --dry-run and --stdout are mutually exclusive.", file=sys.stderr)
        return 2

    if not 1 <= args.quality <= 100:
        print("Error: --quality must be between 1 and 100.", file=sys.stderr)
        return 2

    input_path = args.input
    if not input_path.is_file():
        print(f"Error: input file not found: {input_path}", file=sys.stderr)
        return 1

    suffix = input_path.suffix.lower()
    if suffix in _MARKDOWN_SUFFIXES:
        processor_cls = MarkdownProcessor
    elif suffix in _HTML_SUFFIXES:
        processor_cls = HtmlProcessor
    else:
        print(
            f"Error: unsupported file type '{suffix}'. "
            f"Supported: {', '.join(sorted(_MARKDOWN_SUFFIXES | _HTML_SUFFIXES))}.",
            file=sys.stderr,
        )
        return 2

    if args.in_place:
        output_path = input_path
    elif args.output:
        output_path = Path(args.output)
    else:
        output_path = input_path.with_name(input_path.stem + ".oss" + input_path.suffix)

    if args.obsidian_vault is not None and not args.obsidian_vault.is_dir():
        print(
            f"Error: --obsidian-vault path is not a directory: {args.obsidian_vault}",
            file=sys.stderr,
        )
        return 2

    config = Config.from_env(dry_run=args.dry_run, backend=args.backend)
    processor = processor_cls(
        uploader=OSSUploader(config),
        compress=not args.no_compress,
        quality=args.quality,
        process_remote=args.process_remote,
        verbose=not args.quiet,
        obsidian=not args.no_obsidian,
        obsidian_vault=args.obsidian_vault,
        dry_run=args.dry_run,
    )

    if not args.quiet:
        print(f"📖 Reading {input_path}", file=sys.stderr)
    # Preserve CRLF and mixed line endings even on partial failures.
    content = input_path.read_bytes().decode("utf-8")

    if not args.quiet:
        print("🔄 Processing images...", file=sys.stderr)
    new_content = processor.process(content, input_path.parent)

    if args.dry_run or args.stdout:
        if args.dry_run and not args.quiet:
            print("Dry run — local preview only. No network or file writes.", file=sys.stderr)
        sys.stdout.write(new_content)
    elif output_path == input_path and new_content == content:
        if not args.quiet:
            print("No changes to write.", file=sys.stderr)
    else:
        if not args.quiet:
            verb = "Overwriting" if output_path == input_path else "Writing"
            print(f"💾 {verb} {output_path}", file=sys.stderr)
        output_path.write_bytes(new_content.encode("utf-8"))

    if not args.quiet:
        s = processor.stats
        preview = f"previewed={s['previewed']} " if args.dry_run else ""
        print(
            f"✨ Done. found={s['found']} uploaded={s['uploaded']} "
            f"{preview}skipped={s['skipped']} failed={s['failed']}",
            file=sys.stderr,
        )

    return 0 if processor.stats["failed"] == 0 else 1
