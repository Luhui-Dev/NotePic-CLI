"""Offline tests using the same SigV4 and URL fixtures as NotePic-Obsidian."""
import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

from notepic_oss.cli import main
from notepic_oss.config import Config, S3_PRESETS
from notepic_oss.s3 import sign_request
from notepic_oss.uploader import OSSUploader


ENV = {
    "NOTEPIC_STORAGE_BACKEND": "s3",
    "S3_BUCKET": "photos",
    "S3_REGION": "us-east-1",
    "S3_ACCESS_KEY_ID": "test-id",
    "S3_ACCESS_KEY_SECRET": "test-secret",
}
GATEWAY = dict(ENV, S3_PROVIDER="custom", S3_ADDRESSING="path",
               S3_ENDPOINT="http://127.0.0.1:9000/s3/", S3_PREFIX="/测试 /a!'/",
               S3_PUBLIC_BASE_URL="cdn.example.test/images/", S3_SESSION_TOKEN="test-token")


def config(**overrides):
    with patch.dict(os.environ, dict(ENV, **overrides), clear=True):
        return Config.from_env()


def response(status, body=b""):
    obj = MagicMock()
    obj.__enter__.return_value = obj
    obj.status = status
    obj.read.return_value = body
    return obj


def invoke(env, *args):
    out, err = io.StringIO(), io.StringIO()
    with patch.dict(os.environ, env, clear=True), redirect_stdout(out), redirect_stderr(err):
        code = main(list(args))
    return code, out.getvalue(), err.getvalue()


class S3ConfigTests(unittest.TestCase):
    def test_all_presets(self):
        cases = {
            "aws": ("us-east-1", "photos.s3.us-east-1.amazonaws.com"),
            "aliyun": ("cn-hangzhou", "photos.s3.oss-cn-hangzhou.aliyuncs.com"),
            "tencent": ("ap-guangzhou", "photos.cos.ap-guangzhou.myqcloud.com"),
            "volcengine": ("cn-beijing", "photos.tos-s3-cn-beijing.volces.com"),
            "backblaze": ("us-west-004", "s3.us-west-004.backblazeb2.com/photos"),
        }
        self.assertEqual(set(S3_PRESETS), set(cases) | {"cloudflare", "custom"})
        for provider, (region, base) in cases.items():
            with self.subTest(provider=provider):
                uploader = OSSUploader(config(S3_PROVIDER=provider, S3_REGION=region))
                self.assertEqual(uploader._build_url("x.jpg"), f"https://{base}/x.jpg")
        china = OSSUploader(config(S3_REGION="cn-north-1"))
        self.assertEqual(china._build_url("x"), "https://photos.s3.cn-north-1.amazonaws.com.cn/x")

    def test_r2_public_base(self):
        endpoint = "account.r2.cloudflarestorage.com"
        cfg = config(S3_PROVIDER="cloudflare", S3_REGION="", S3_ENDPOINT=endpoint,
                     S3_PUBLIC_BASE_URL="https://cdn.example.org/img")
        self.assertEqual((cfg.s3.region, cfg.s3.addressing), ("auto", "path"))
        uploader = OSSUploader(cfg)
        self.assertEqual(uploader._build_url("a.png"), "https://cdn.example.org/img/a.png")
        self.assertTrue(uploader.is_own_url("https://" + endpoint + "/photos/a.png"))

    def test_invalid_configuration_fails_before_network(self):
        for invalid in [
            dict(S3_PROVIDER="unknown"), dict(S3_PROVIDER="custom"),
            dict(S3_PROVIDER="custom", S3_ENDPOINT="example.test"),
            dict(S3_PROVIDER="cloudflare", S3_ENDPOINT="example.test"),
            dict(S3_PROVIDER="aliyun", S3_ADDRESSING="path"),
            dict(S3_BUCKET="bad/name"), dict(S3_BUCKET=""), dict(S3_REGION=""),
            dict(S3_PREFIX="blog/../images"), dict(S3_ADDRESSING="auto"),
            dict(S3_ENDPOINT="http://127.0.0.1:9000"), dict(S3_ENDPOINT="ftp://cdn.test"),
            dict(S3_ENDPOINT="https://user:secret@example.test"),
            dict(S3_ENDPOINT="example.test?bad"), dict(S3_ENDPOINT="example.test:invalid"),
            dict(S3_PUBLIC_BASE_URL="cdn.test/path#fragment"),
            dict(S3_ACCESS_KEY_ID="", OSS_ACCESS_KEY_ID="legacy"),
        ]:
            with self.subTest(invalid=invalid), self.assertRaises((ValueError, EnvironmentError)):
                config(**invalid)

    def test_gateway_and_cdn_boundaries(self):
        uploader = OSSUploader(config(**GATEWAY))
        for url in ("https://cdn.example.test/images/a.jpg", "http://127.0.0.1:9000/s3/photos/a.jpg"):
            self.assertTrue(uploader.is_own_url(url))
        for url in ("https://cdn.example.test/images-other/a.jpg", "https://cdn.example.test.evil/images/a",
                    "http://127.0.0.1:9000/s3/photos2/a.jpg", "http://cdn.example.test/images/a.jpg",
                    "https://other.test/?u=https://cdn.example.test/images/a.jpg"):
            self.assertFalse(uploader.is_own_url(url))

    def test_custom_virtual_address_and_escaped_path(self):
        uploader = OSSUploader(config(S3_PROVIDER="custom", S3_ADDRESSING="virtual",
                                      S3_ENDPOINT="store.test:9443/api%2fv1/"))
        self.assertEqual(uploader._build_url("a b/#.png"),
                         "https://photos.store.test:9443/api%2Fv1/a%20b/%23.png")

    def test_native_remains_default(self):
        env = dict(ENV, OSS_BUCKET="blog", OSS_ACCESS_KEY_ID="old",
                   OSS_ACCESS_KEY_SECRET="old-secret", OSS_ENDPOINT="https://oss.example.org")
        del env["NOTEPIC_STORAGE_BACKEND"]
        with patch.dict(os.environ, env, clear=True):
            cfg = Config.from_env()
            self.assertIsNone(cfg.s3)
            self.assertEqual(OSSUploader(cfg)._build_url("a"), "https://blog.oss.example.org/a")
            self.assertEqual(Config.from_env(backend="s3").access_key_id, "test-id")


class S3TransportTests(unittest.TestCase):
    def test_signature_matches_aws_vector(self):
        cfg = config(S3_ACCESS_KEY_ID="AKIAIOSFODNN7EXAMPLE",
                     S3_ACCESS_KEY_SECRET="wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY")
        result = sign_request(cfg, "GET", "https://examplebucket.s3.amazonaws.com/test.txt",
                              {"range": "bytes=0-9"}, now=datetime(2013, 5, 24, tzinfo=timezone.utc))
        self.assertTrue(result["Authorization"].endswith(
            "Signature=f0e8bdb87c964420e857bd35b5d6ed310bd44f0170aba48dd91039c6036bdb41"))

    @patch("http.client.HTTPConnection")
    def test_signed_upload_and_deduplication(self, transport):
        cfg = config(**GATEWAY)
        uploader = OSSUploader(cfg)
        conn = transport.return_value
        conn.getresponse.side_effect = [response(404), response(200), response(200)]
        data = bytes([1, 2, 3])
        path = "%E6%B5%8B%E8%AF%95%20/a%21%27/039058c6f2c0cb492c533b0a.png"
        expected = "https://cdn.example.test/images/" + path
        self.assertEqual(uploader.preview_url(data, ".png"), expected)
        transport.assert_not_called()
        self.assertEqual(uploader.upload(data, ".png"), expected)
        self.assertEqual(uploader.upload(data, "PNG"), expected)
        transport.assert_called_with("127.0.0.1", 9000, timeout=30)
        requests = conn.request.call_args_list
        self.assertEqual([r.args[0] for r in requests], ["HEAD", "PUT", "HEAD"])
        for r in requests:
            self.assertEqual(r.args[1], "/s3/photos/" + path)
            h = r.kwargs["headers"]
            self.assertEqual(h["host"], "127.0.0.1:9000")
            self.assertEqual(h["x-amz-security-token"], "test-token")
            self.assertIn("/us-east-1/s3/aws4_request", h["Authorization"])
        self.assertEqual(requests[1].kwargs["body"], data)
        put_headers = requests[1].kwargs["headers"]
        self.assertEqual(put_headers["content-type"], "image/png")
        self.assertEqual(put_headers["x-amz-content-sha256"],
                         "039058c6f2c0cb492c533b0a4d14ef77cc0f78abccced5287d84a1a2011cfb81")

    @patch("http.client.HTTPSConnection")
    def test_403_redirect_and_server_error_do_not_upload(self, transport):
        conn = transport.return_value
        for status in (403, 301, 500):
            with self.subTest(status=status):
                conn.reset_mock()
                conn.getresponse.return_value = response(status)
                with self.assertRaisesRegex(RuntimeError, str(status)):
                    OSSUploader(config()).upload(b"abc", "jpg")
                self.assertEqual(conn.request.call_count, 1)

    @patch("http.client.HTTPSConnection")
    def test_probe_success_and_read_failure_both_clean_up(self, transport):
        conn = transport.return_value
        for read_status in (200, 404, 500):
            with self.subTest(status=read_status):
                conn.reset_mock()
                conn.getresponse.side_effect = [response(s) for s in (404, 200, read_status, 204)]
                status, out, err = invoke(dict(ENV, S3_PREFIX="blog"), "test-connection")
                self.assertEqual(status, 0 if read_status == 200 else 1)
                requests = conn.request.call_args_list
                self.assertEqual([r.args[0] for r in requests], ["HEAD", "PUT", "HEAD", "DELETE"])
                self.assertEqual(len({r.args[1] for r in requests}), 1)
                self.assertTrue(requests[0].args[1].startswith("/blog/.notepic-probe-"))
                self.assertEqual(requests[1].kwargs["body"], b"O")
                self.assertNotIn("test-secret", out + err)

    @patch("http.client.HTTPSConnection")
    def test_probe_never_overwrites_or_deletes_on_initial_failure(self, transport):
        conn = transport.return_value
        for statuses in ((200,), (403,), (404, 403)):
            conn.reset_mock()
            conn.getresponse.side_effect = [response(s) for s in statuses]
            code, _, _ = invoke(ENV, "test-connection")
            self.assertEqual(code, 1)
            self.assertEqual(conn.request.call_count, len(statuses))

    @patch("http.client.HTTPSConnection")
    def test_cleanup_error_reports_probe_key(self, transport):
        conn = transport.return_value
        conn.getresponse.side_effect = [response(404), response(200), response(200),
                                        response(403, b"<Code>AccessDenied</Code>")]
        status, _, err = invoke(ENV, "test-connection")
        self.assertEqual(status, 1)
        self.assertIn(".notepic-probe-", err)
        self.assertIn("AccessDenied", err)

    @patch("oss2.Bucket")
    def test_native_probe(self, bucket):
        env = dict(OSS_BUCKET="photos", OSS_ENDPOINT="oss.example.org",
                   OSS_ACCESS_KEY_ID="id", OSS_ACCESS_KEY_SECRET="secret")
        bucket.return_value.object_exists.side_effect = [False, True]
        status, _, _ = invoke(env, "test-connection")
        self.assertEqual(status, 0)
        key = bucket.return_value.put_object.call_args.args[0]
        bucket.return_value.delete_object.assert_called_once_with(key)

    @patch("http.client.HTTPSConnection")
    def test_cli_dry_run_from_env_file(self, transport):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            env = folder / "profile.env"
            env.write_text("S3_PROVIDER=aliyun\nS3_REGION=cn-hangzhou\nS3_BUCKET=images\n")
            note = folder / "note.md"
            note.write_text("![](a.png)")
            (folder / "a.png").write_bytes(b"abc")
            code, out, err = invoke({}, "upload", "--backend", "s3", "--env-file", str(env),
                                    "--dry-run", "--no-compress", str(note))
            self.assertEqual(code, 0, err)
            self.assertEqual(out, "![](https://images.s3.oss-cn-hangzhou.aliyuncs.com/"
                                  "ba7816bf8f01cfea414140de.png)")
            transport.assert_not_called()
