"""Configuration loaded entirely from environment variables.

All sensitive credentials and OSS settings are read from the OS environment.
This keeps secrets out of the codebase and the article files.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
from urllib.parse import quote, unquote, urlsplit


# Endpoint templates and defaults match NotePic-Obsidian/src/storagePresets.ts.
# An empty endpoint or addressing mode must be supplied by the user.
S3_PRESETS = {
    "aws": ("s3.{region}.amazonaws.com", "virtual"),
    "aliyun": ("s3.oss-{region}.aliyuncs.com", "virtual"),
    "tencent": ("cos.{region}.myqcloud.com", "virtual"),
    "cloudflare": ("", "path"),
    "volcengine": ("tos-s3-{region}.volces.com", "virtual"),
    "backblaze": ("s3.{region}.backblazeb2.com", "path"),
    "custom": ("", ""),
}


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, "").strip() or default


def _required(*names: str) -> None:
    missing = [name for name in names if not _env(name)]
    if missing:
        raise EnvironmentError("Missing required environment variables: "
                               + ", ".join(missing) + ". See .env.example.")


def _base_url(value: str, name: str) -> str:
    """Normalize a gateway/CDN base without decoding escaped path separators."""
    try:
        url = urlsplit(value if "://" in value else "https://" + value)
        port = url.port
        host = url.hostname
        if (url.scheme not in ("http", "https") or not host or "@" in url.netloc
                or port == 0 or not re.fullmatch(r"[a-zA-Z0-9._:-]+", host.encode("idna").decode("ascii"))
                or re.search(r"[?#\\\x00-\x1f\x7f]", value) or re.search(r"\s", url.netloc)
                or any(unquote(seg) in (".", "..") for seg in url.path.split("/"))
                or re.search(r"%(?![0-9a-fA-F]{2})", url.path)):
            raise ValueError
        host = f"[{host}]" if ":" in host else host.encode("idna").decode("ascii")
    except ValueError:
        raise ValueError(f"Invalid {name}: use an HTTP(S) base URL without "
                         "credentials, dot segments, query or fragment.") from None
    if port is not None and port != (443 if url.scheme == "https" else 80):
        host += f":{port}"
    path = quote(url.path.rstrip("/"), safe="/%")
    path = re.sub(r"%[0-9a-fA-F]{2}", lambda m: m.group().upper(), path)
    return f"{url.scheme}://{host}{path}"


@dataclass(frozen=True)
class S3Settings:
    provider: str
    region: str
    addressing: str
    session_token: str = field(default="", repr=False)


@dataclass
class Config:
    access_key_id: str = field(repr=False)
    access_key_secret: str = field(repr=False)
    endpoint: str
    bucket: str
    prefix: str = ""
    custom_domain: str = ""
    s3: Optional[S3Settings] = None

    @classmethod
    def from_env(cls, *, dry_run: bool = False, backend: Optional[str] = None) -> "Config":
        backend = backend or _env("NOTEPIC_STORAGE_BACKEND", "aliyun").lower()
        if backend == "s3":
            return cls._s3_from_env(dry_run)
        if backend != "aliyun":
            raise ValueError("NOTEPIC_STORAGE_BACKEND must be aliyun or s3.")
        _required("OSS_ENDPOINT", "OSS_BUCKET")
        if not dry_run:
            _required("OSS_ACCESS_KEY_ID", "OSS_ACCESS_KEY_SECRET")
        return cls(
            access_key_id="" if dry_run else os.environ["OSS_ACCESS_KEY_ID"],
            access_key_secret="" if dry_run else os.environ["OSS_ACCESS_KEY_SECRET"],
            endpoint=_env("OSS_ENDPOINT").rstrip("/"),
            bucket=_env("OSS_BUCKET"),
            prefix=_env("OSS_PREFIX").strip("/"),
            custom_domain=_env("OSS_CUSTOM_DOMAIN").strip("/"),
        )

    @classmethod
    def _s3_from_env(cls, dry_run: bool) -> "Config":
        provider = _env("S3_PROVIDER", "aws").lower()
        if provider not in S3_PRESETS:
            raise ValueError("S3_PROVIDER must be one of: " + ", ".join(S3_PRESETS))
        template, addressing = S3_PRESETS[provider]
        region = _env("S3_REGION", "auto" if provider == "cloudflare" else "")
        if not re.fullmatch(r"[a-z0-9-]+", region):
            raise ValueError("Set S3_REGION to a valid signing region.")
        if provider == "aws" and region.startswith("cn-"):
            template += ".cn"
        endpoint = _env("S3_ENDPOINT", template.format(region=region))
        if not endpoint:
            raise ValueError(f"S3_ENDPOINT is required for {provider}.")
        endpoint = _base_url(endpoint, "S3_ENDPOINT")
        addressing = _env("S3_ADDRESSING", addressing).lower()
        if addressing not in ("virtual", "path"):
            raise ValueError("S3_ADDRESSING must be virtual or path.")
        if provider == "aliyun" and addressing != "virtual":
            raise ValueError("The aliyun S3 preset requires S3_ADDRESSING=virtual.")
        host = urlsplit(endpoint).hostname
        if addressing == "virtual" and (":" in host or re.fullmatch(r"[0-9.]+", host)):
            raise ValueError("Use S3_ADDRESSING=path with an IP endpoint.")
        bucket = _env("S3_BUCKET")
        if not re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?", bucket) or ".." in bucket:
            raise ValueError("Set S3_BUCKET to a valid bucket name.")
        prefix = _env("S3_PREFIX").strip("/")
        if any(part in (".", "..") for part in prefix.split("/")):
            raise ValueError("S3_PREFIX cannot contain '.' or '..' segments.")
        public = _env("S3_PUBLIC_BASE_URL")
        if provider == "cloudflare" and not public:
            raise ValueError("S3_PUBLIC_BASE_URL is required for Cloudflare R2.")
        if not dry_run:
            _required("S3_ACCESS_KEY_ID", "S3_ACCESS_KEY_SECRET")
        return cls(
            access_key_id="" if dry_run else _env("S3_ACCESS_KEY_ID"),
            access_key_secret="" if dry_run else _env("S3_ACCESS_KEY_SECRET"),
            endpoint=endpoint, bucket=bucket, prefix=prefix,
            custom_domain=_base_url(public, "S3_PUBLIC_BASE_URL") if public else "",
            s3=S3Settings(provider, region, addressing,
                          "" if dry_run else _env("S3_SESSION_TOKEN")),
        )


def load_env_file(path: str | Path) -> int:
    """Lightweight .env loader (no external dependency).

    Lines like KEY=VALUE are loaded into os.environ, but only if the key is
    not already set. Lines starting with # are ignored. Quotes around the
    value are stripped.
    """
    p = Path(path)
    if not p.is_file():
        return 0

    loaded = 0
    for raw in p.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if (value.startswith('"') and value.endswith('"')) or (
            value.startswith("'") and value.endswith("'")
        ):
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value
            loaded += 1
    return loaded
