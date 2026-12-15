"""Offline regression tests for parsing, preview and writeback."""
import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from notepic_oss.cli import main
from notepic_oss.processor import HtmlProcessor, MarkdownProcessor


class SafetyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.note = self.root / "note.md"
        self.url = "https://cdn.example.org/image.png"
        self.uploader = Mock()
        self.uploader.is_own_url.return_value = False
        self.uploader.upload.return_value = self.url
        (self.root / "a.png").write_bytes(b"abc")

    def process(self, text, cls=MarkdownProcessor, **opts):
        processor = cls(self.uploader, compress=False, verbose=False, **opts)
        return processor.process(text, self.root)

    def test_only_image_definitions_are_read(self):
        text = ('[pdf]: <paper.pdf> "title"\n[doc]: README\n'
                '[site]: https://example.org/page?image=a.png\n'
                '[paper]: https://example.org/paper.pdf#image.png\n')
        processor = MarkdownProcessor(self.uploader, process_remote=True, verbose=False)
        with patch.object(processor, "_read_image") as read:
            self.assertEqual(processor.process(text, self.root), text)
            read.assert_not_called()
        self.assertEqual(processor.stats["failed"], 0)

    def test_image_definition_preserves_format(self):
        text = '  [cover]:   <a.png?size=2#top>  "cover"\r\n'
        self.assertEqual(self.process(text), text.replace("a.png?size=2#top", self.url))
        self.uploader.upload.assert_called_once_with(b"abc", ".png")

    def test_missing_skipped_and_failed_references_are_unchanged(self):
        self.uploader.upload.side_effect = RuntimeError("failed")
        text = ("![a](  <a.png>  'title' )\n![[a.png|100]]\n"
                "![x](<missing file.png>)\n  [img]:   <a.png>  'title'\n"
                "<IMG SRC = 'a.png'>\n![x]( <https://example.org/a.png> )\n"
                "<img src = 'data:image/png;base64,AAAA'>")
        self.assertEqual(self.process(text), text)

    def test_only_real_src_is_rewritten(self):
        text = """<IMG data-src="b.png" title='A > B src="bogus.png"' SRC = 'a.png' />
<img data-src="b.png"><img data-src="b.png" src={foo}><img-card src="b.png">"""
        (self.root / "b.png").write_bytes(b"wrong")
        for cls in (MarkdownProcessor, HtmlProcessor):
            with self.subTest(cls=cls):
                self.uploader.reset_mock()
                self.assertEqual(self.process(text, cls), text.replace("a.png", self.url))
                self.uploader.upload.assert_called_once_with(b"abc", ".png")

    def test_protected_regions_in_markdown_and_html(self):
        inside = '![x](a.png) <img src="a.png"> ![[a.png]]\n[x]: a.png\n'
        regions = ["<!--" + inside + "-->"]
        regions += [f"<{tag}>{inside}</{tag}>" for tag in ("script", "style", "pre", "code")]
        for cls in (MarkdownProcessor, HtmlProcessor):
            text = "\n".join(regions)
            if cls is MarkdownProcessor:
                text += "\n\x60\x60\x60\n" + inside + "\x60\x60\x60\n\x60![](a.png)\x60"
            self.assertEqual(self.process(text, cls), text)
            self.uploader.upload.assert_not_called()

    def run_cli(self, *args, credentials=True, fail=False):
        env = {"OSS_ENDPOINT": "oss.example.org", "OSS_BUCKET": "images", "OSS_PREFIX": "blog"}
        if credentials:
            env.update(OSS_ACCESS_KEY_ID="id", OSS_ACCESS_KEY_SECRET="secret")
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.dict(os.environ, env, clear=True), patch("oss2.Bucket") as bucket, \
                patch("urllib.request.urlopen") as request, \
                redirect_stdout(stdout), redirect_stderr(stderr):
            bucket.return_value.object_exists.return_value = False
            if fail:
                bucket.return_value.put_object.side_effect = RuntimeError("failed")
            status = main(["upload", str(self.note), "--no-compress", *args])
            request.assert_not_called()
        return status, stdout.getvalue(), stderr.getvalue(), bucket

    def test_preview_is_offline_and_never_writes(self):
        text = "![](a.png) ![](https://example.org/remote.jpg)"
        self.note.write_text(text)
        for credentials in (True, False):
            with self.subTest(credentials=credentials):
                status, out, err, bucket = self.run_cli(
                    "--dry-run", "--process-remote", "--in-place", credentials=credentials)
                self.assertEqual(status, 0)
                bucket.assert_not_called()
                self.assertIn("uploaded=0", err)
                self.assertIn("previewed=1", err)
                self.assertEqual(out, text.replace("a.png", "https://images.oss.example.org/blog/"
                                                   "ba7816bf8f01cfea414140de.png"))
                self.assertEqual(self.note.read_text(), text)
                self.assertFalse((self.root / "note.oss.md").exists())

    def test_stdout_upload_matches_preview_and_does_not_create_output(self):
        self.note.write_text("![](a.png) ![](a.png)")
        preview = self.run_cli("--dry-run")[1]
        status, out, _, bucket = self.run_cli("--stdout")
        self.assertEqual(status, 0)
        self.assertEqual(out, preview)
        bucket.return_value.put_object.assert_called_once()
        self.assertFalse((self.root / "note.oss.md").exists())

    def test_failed_in_place_preserves_bytes(self):
        data = b"![x]( <a.png> )\r\n[doc]: paper.pdf\r\n"
        self.note.write_bytes(data)
        self.assertEqual(self.run_cli("--in-place", fail=True)[0], 1)
        self.assertEqual(self.note.read_bytes(), data)

    def test_preview_fails_for_missing_file_and_preserves_reference(self):
        self.note.write_text("![x](<no image.png>)")
        status, out, _, bucket = self.run_cli("--dry-run")
        self.assertEqual(status, 1)
        self.assertEqual(out, self.note.read_text())
        bucket.assert_not_called()

    def test_local_non_images_in_inline_syntax_are_not_read(self):
        text = '![](paper.pdf?x=.png) <img src="README"> ![](.env)'
        with patch.object(MarkdownProcessor, "_read_image") as read:
            self.assertEqual(self.process(text), text)
            read.assert_not_called()

    def test_successful_and_failed_items_keep_their_own_formatting(self):
        text = "![ok]( <a.png>  'title' )\r\n![x](<missing file.png>)\n<IMG SRC = 'a.png'>"
        self.note.write_bytes(text.encode())
        status, _, _, bucket = self.run_cli("--in-place")
        self.assertEqual(status, 1)
        expected = text.replace("a.png", "https://images.oss.example.org/blog/ba7816bf8f01cfea414140de.png")
        self.assertEqual(self.note.read_bytes(), expected.encode())
        bucket.return_value.put_object.assert_called_once()

    def test_live_upload_still_requires_credentials(self):
        self.note.write_text("![](a.png)")
        status, _, _, bucket = self.run_cli(credentials=False)
        self.assertEqual(status, 1)
        bucket.assert_not_called()
        self.assertFalse((self.root / "note.oss.md").exists())
