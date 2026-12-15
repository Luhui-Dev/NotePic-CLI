"""S3 object operations. Sign the same encoded path that goes on the wire."""

from __future__ import annotations

import hashlib
import hmac
import http.client
import re
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import quote, urlsplit

from .config import Config


def object_url(config: Config, key: str, *, public: bool = False) -> str:
    if public and config.custom_domain:
        base = config.custom_domain
    elif config.s3.addressing == "virtual":
        endpoint = urlsplit(config.endpoint)
        base = endpoint._replace(netloc=f"{config.bucket}.{endpoint.netloc}").geturl()
    else:
        base = f"{config.endpoint}/{config.bucket}"
    return base + "/" + quote(key, safe="/")


def is_own_url(config: Config, value: str) -> bool:
    try:
        target = urlsplit(value)
        if target.scheme not in ("http", "https") or "@" in target.netloc:
            return False
        for public in (False, True):
            base = urlsplit(object_url(config, "", public=public))
            default_port = 443 if base.scheme == "https" else 80
            if (target.scheme == base.scheme and target.hostname == base.hostname
                    and (target.port or default_port) == (base.port or default_port)
                    and target.path.startswith(base.path)):
                return True
    except ValueError:
        return False
    return False


def sign_request(config: Config, method: str, url: str, headers: dict[str, str],
                 body: bytes = b"", *, now: Optional[datetime] = None) -> dict[str, str]:
    """SigV4 header authentication for object URLs without query parameters."""
    target = urlsplit(url)
    if target.query or target.fragment:
        raise ValueError("S3 object requests cannot contain a query or fragment.")
    timestamp = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    date = timestamp[:8]
    payload_hash = hashlib.sha256(body).hexdigest()
    signed = {k.lower(): v for k, v in headers.items()}
    signed.update({
        "host": target.netloc,
        "x-amz-content-sha256": payload_hash,
        "x-amz-date": timestamp,
    })
    if config.s3.session_token:
        signed["x-amz-security-token"] = config.s3.session_token
    names = sorted(signed)
    signed_names = ";".join(names)
    canonical_headers = "".join(f"{k}:{' '.join(signed[k].split())}\n" for k in names)
    canonical = "\n".join((method, target.path, "", canonical_headers, signed_names, payload_hash))
    scope = (date, config.s3.region, "s3", "aws4_request")
    to_sign = "\n".join(("AWS4-HMAC-SHA256", timestamp, "/".join(scope),
                         hashlib.sha256(canonical.encode()).hexdigest()))
    key = ("AWS4" + config.access_key_secret).encode()
    for part in scope:
        key = hmac.digest(key, part.encode(), "sha256")
    signature = hmac.digest(key, to_sign.encode(), "sha256").hex()
    signed["Authorization"] = (
        f"AWS4-HMAC-SHA256 Credential={config.access_key_id}/{'/'.join(scope)},"
        f"SignedHeaders={signed_names},Signature={signature}"
    )
    return signed


class S3Bucket:
    """Subset of the bucket API used by the shared upload and probe paths."""

    def __init__(self, config: Config):
        self.config = config

    def _request(self, method: str, key: str, data: bytes = b"",
                 headers: Optional[dict[str, str]] = None) -> bool:
        url = object_url(self.config, key)
        target = urlsplit(url)
        signed = sign_request(self.config, method, url, headers or {}, data)
        # Never follow redirects carrying credentials. An endpoint mismatch
        # requires a new region/host and a new signature.
        transport = http.client.HTTPSConnection if target.scheme == "https" else http.client.HTTPConnection
        conn = transport(target.hostname, target.port, timeout=30)
        try:
            conn.request(method, target.path, body=data if method == "PUT" else None, headers=signed)
            with conn.getresponse() as response:
                status = response.status
                if 200 <= status < 300:
                    return True
                if method == "HEAD" and status == 404:
                    return False
                if method == "HEAD" and status == 403:
                    raise RuntimeError("S3 HEAD returned 403. Check object read and bucket list "
                                       "permissions. Missing objects must return 404.")
                # Do not echo arbitrary provider responses or signed request headers.
                code = re.search(rb"<Code>([a-zA-Z0-9_-]{1,80})</Code>", response.read(8192))
                detail = " " + code[1].decode() if code else ""
                raise RuntimeError(f"S3 {method} returned HTTP {status}{detail}. "
                                   "Check endpoint, region and permissions.")
        except (OSError, http.client.HTTPException, ValueError) as exc:
            raise RuntimeError(f"S3 {method} failed at {target.netloc} ({type(exc).__name__}).") from None
        finally:
            conn.close()

    def object_exists(self, key: str) -> bool:
        return self._request("HEAD", key)

    def put_object(self, key: str, data: bytes, headers: Optional[dict[str, str]] = None) -> None:
        self._request("PUT", key, data, headers)

    def delete_object(self, key: str) -> None:
        self._request("DELETE", key)
