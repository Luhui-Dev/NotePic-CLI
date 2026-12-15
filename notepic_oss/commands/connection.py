"""Check object access without taking a document as input."""

from __future__ import annotations

import argparse
import sys

from ..config import Config


def configure(parser: argparse.ArgumentParser) -> None:
    parser.set_defaults(handler=run)


def run(args: argparse.Namespace) -> int:
    from ..uploader import OSSUploader

    config = Config.from_env(backend=args.backend)
    uploader = OSSUploader(config)
    backend = f"S3/{config.s3.provider}" if config.s3 else "Aliyun OSS"
    try:
        uploader.probe()
    except Exception as exc:
        print(f"{backend} connection test failed: {exc}", file=sys.stderr)
        return 1
    if not args.quiet:
        print(f"{backend} connection test passed. Probe deleted from {config.bucket}.")
    return 0
