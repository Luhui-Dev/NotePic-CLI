"""Shared uploader for S3-compatible storage and the legacy native OSS API.

Uses content-hashed filenames so that re-uploading the same image is a no-op,
which makes runs idempotent and keeps the bucket clean.
"""

from __future__ import annotations

import hashlib
import secrets
from functools import cached_property

try:
    import oss2
except ImportError as e:  # pragma: no cover
    raise ImportError(
        "oss2 is required to upload to Aliyun OSS. "
        "Install it with: pip install oss2"
    ) from e

from . import s3
from .config import Config

# §3.4 Content-Type table — a static, platform-independent lookup so this
# doesn't depend on the OS's mime database (which is what `mimetypes.guess_type`
# reads, and isn't guaranteed to agree with this table). Must stay in sync with
# the Obsidian plugin's MIME table in src/core/uploader.ts.
_CONTENT_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".svg": "image/svg+xml",
    ".avif": "image/avif",
    ".bmp": "image/bmp",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
    ".ico": "image/x-icon",
}


class OSSUploader:
    def __init__(self, config: Config):
        self.config = config

    @cached_property
    def bucket(self) -> oss2.Bucket | s3.S3Bucket:
        if self.config.s3:
            return s3.S3Bucket(self.config)
        auth = oss2.Auth(self.config.access_key_id, self.config.access_key_secret)
        return oss2.Bucket(auth, self.config.endpoint, self.config.bucket)

    def _key_and_ext(self, data: bytes, ext: str) -> tuple[str, str]:
        ext = ext.lower()
        if not ext.startswith("."):
            ext = "." + ext

        digest = hashlib.sha256(data).hexdigest()[:24]
        filename = f"{digest}{ext}"
        key = f"{self.config.prefix}/{filename}" if self.config.prefix else filename
        return key, ext

    def preview_url(self, data: bytes, ext: str) -> str:
        """Derive the public URL without constructing an OSS client."""
        key, _ = self._key_and_ext(data, ext)
        return self._build_url(key)

    def upload(self, data: bytes, ext: str) -> str:
        """Upload bytes and return the public URL."""
        key, ext = self._key_and_ext(data, ext)
        if not self.bucket.object_exists(key):
            content_type = _CONTENT_TYPES.get(ext)
            headers = {"Content-Type": content_type} if content_type else None
            self.bucket.put_object(key, data, headers=headers)

        return self._build_url(key)

    def probe(self) -> None:
        """Exercise deduplication, write and read access on a unique object."""
        prefix = self.config.prefix + "/" if self.config.prefix else ""
        key = prefix + ".notepic-probe-" + secrets.token_hex(16)
        if self.bucket.object_exists(key):
            raise RuntimeError("Expected a missing probe object. Refusing to overwrite it.")
        self.bucket.put_object(key, b"O", headers={"Content-Type": "text/plain"})
        try:
            if not self.bucket.object_exists(key):
                raise RuntimeError("Cannot read the uploaded probe object.")
        finally:
            try:
                self.bucket.delete_object(key)
            except Exception as exc:
                raise RuntimeError(f"Probe cleanup failed. Check DELETE permission and "
                                   f"remove {key} manually. {exc}") from exc

    def _build_url(self, key: str) -> str:
        if self.config.s3:
            return s3.object_url(self.config, key, public=True)
        if self.config.custom_domain:
            domain = self.config.custom_domain
            if not domain.startswith(("http://", "https://")):
                domain = "https://" + domain
            return f"{domain}/{key}"

        endpoint = self.config.endpoint
        for prefix in ("https://", "http://"):
            if endpoint.startswith(prefix):
                endpoint = endpoint[len(prefix):]
                break
        return f"https://{self.config.bucket}.{endpoint}/{key}"

    def is_own_url(self, url: str) -> bool:
        """Return True if the URL is already on this bucket / custom domain."""
        if not url:
            return False
        if self.config.s3:
            return s3.is_own_url(self.config, url)
        if self.config.custom_domain and self.config.custom_domain in url:
            return True
        host_marker = f"{self.config.bucket}."
        endpoint = self.config.endpoint
        for prefix in ("https://", "http://"):
            if endpoint.startswith(prefix):
                endpoint = endpoint[len(prefix):]
                break
        return host_marker in url and endpoint in url
