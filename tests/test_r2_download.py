#!/usr/bin/env python3
"""
Unit tests for Cloudflare R2 download, presign, and utilities.
"""

import http.server
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import MagicMock

from r2_download import (
    DownloadProgress,
    create_r2_client,
    download_from_r2,
    download_from_url,
    extract_filename_from_url,
    format_bytes,
    generate_presigned_download_url,
    is_url,
    load_dotenv,
)


class TestFormattingAndParsing(unittest.TestCase):
    def test_format_bytes(self):
        self.assertEqual(format_bytes(0), "0 B")
        self.assertEqual(format_bytes(500), "500 B")
        self.assertEqual(format_bytes(1024), "1.0 KB")
        self.assertEqual(format_bytes(1024 * 1024), "1.0 MB")
        self.assertEqual(format_bytes(1024 * 1024 * 1024 * 2.5), "2.5 GB")

    def test_is_url(self):
        self.assertTrue(is_url("http://example.com/avatar.zip"))
        self.assertTrue(
            is_url(
                "https://my-bucket.72eb203e2db50477ccfcc37f8680a8d5.r2.cloudflarestorage.com/avatar.zip?X-Amz-Algorithm=AWS4-HMAC-SHA256"
            )
        )
        self.assertFalse(is_url("avatar.zip"))
        self.assertFalse(is_url("path/to/avatar.zip"))
        self.assertFalse(is_url("r2://my-bucket/avatar.zip"))

    def test_extract_filename_from_url(self):
        url = (
            "https://my-bucket.72eb203e2db50477ccfcc37f8680a8d5.r2.cloudflarestorage.com/avatar.zip"
            "?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Expires=86400"
        )
        self.assertEqual(extract_filename_from_url(url), "avatar.zip")

        url_with_spaces = "https://example.com/my%20test%20file.pdf?v=1"
        self.assertEqual(extract_filename_from_url(url_with_spaces), "my test file.pdf")

        url_no_path = "https://example.com/"
        self.assertEqual(extract_filename_from_url(url_no_path, default="fallback.bin"), "fallback.bin")


class MockHttpHandler(http.server.BaseHTTPRequestHandler):
    payload = b"R2 DOWNLOAD TEST CONTENT 1234567890" * 100

    def do_GET(self):
        if self.path.startswith("/avatar.zip"):
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Length", str(len(self.payload)))
            self.end_headers()
            self.wfile.write(self.payload)
        elif self.path.startswith("/forbidden"):
            self.send_response(403)
            self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        # Silence HTTP server logs during test run
        pass


class TestUrlDownload(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.HTTPServer(("127.0.0.1", 0), MockHttpHandler)
        cls.port = cls.server.server_port
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_download_from_url_success(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            out_file = Path(tmpdir) / "output_avatar.zip"
            url = f"http://127.0.0.1:{self.port}/avatar.zip?token=xyz"
            success = download_from_url(url, output_path=str(out_file), chunk_size=128)
            self.assertTrue(success)
            self.assertTrue(out_file.exists())
            self.assertEqual(out_file.read_bytes(), MockHttpHandler.payload)

    def test_download_from_url_403(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            out_file = Path(tmpdir) / "forbidden.zip"
            url = f"http://127.0.0.1:{self.port}/forbidden"
            success = download_from_url(url, output_path=str(out_file))
            self.assertFalse(success)
            self.assertFalse(out_file.exists())

    def test_download_from_url_404(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            out_file = Path(tmpdir) / "notfound.zip"
            url = f"http://127.0.0.1:{self.port}/notfound"
            success = download_from_url(url, output_path=str(out_file))
            self.assertFalse(success)
            self.assertFalse(out_file.exists())


class TestPresignedUrlGeneration(unittest.TestCase):
    def test_generate_presigned_download_url(self):
        mock_client = MagicMock()
        mock_client.generate_presigned_url.return_value = "https://my-bucket.r2.cloudflarestorage.com/avatar.zip?presigned"

        url = generate_presigned_download_url(
            mock_client,
            bucket="my-bucket",
            key="avatar.zip",
            expires_in=3600,
        )
        self.assertEqual(url, "https://my-bucket.r2.cloudflarestorage.com/avatar.zip?presigned")
        mock_client.generate_presigned_url.assert_called_once_with(
            ClientMethod="get_object",
            Params={"Bucket": "my-bucket", "Key": "avatar.zip"},
            ExpiresIn=3600,
        )

    def test_generate_presigned_url_with_r2_uri(self):
        mock_client = MagicMock()
        mock_client.generate_presigned_url.return_value = "https://mock-url"

        url = generate_presigned_download_url(
            mock_client,
            bucket="default-bucket",
            key="r2://custom-bucket/photos/sample.jpg",
            expires_in=7200,
        )
        self.assertEqual(url, "https://mock-url")
        mock_client.generate_presigned_url.assert_called_once_with(
            ClientMethod="get_object",
            Params={"Bucket": "custom-bucket", "Key": "photos/sample.jpg"},
            ExpiresIn=7200,
        )


class TestR2Download(unittest.TestCase):
    def test_download_from_r2_success(self):
        mock_client = MagicMock()
        mock_client.head_object.return_value = {"ContentLength": 1024}

        with tempfile.TemporaryDirectory() as tmpdir:
            out_file = Path(tmpdir) / "downloaded.bin"

            def fake_download_file(Bucket, Key, Filename, Callback):
                Path(Filename).write_bytes(b"x" * 1024)
                Callback(1024)

            mock_client.download_file.side_effect = fake_download_file

            success = download_from_r2(
                mock_client,
                bucket="my-bucket",
                key="avatar.zip",
                output_path=str(out_file),
            )
            self.assertTrue(success)
            self.assertTrue(out_file.exists())
            self.assertEqual(out_file.stat().st_size, 1024)


class TestDotEnvLoading(unittest.TestCase):
    def test_load_dotenv(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            env_file = Path(tmpdir) / ".env"
            env_file.write_text("TEST_R2_KEY_XYZ=hello_world\n# comment\nANOTHER_KEY='value_123'\n")
            load_dotenv(env_file)
            self.assertEqual(os.environ.get("TEST_R2_KEY_XYZ"), "hello_world")
            self.assertEqual(os.environ.get("ANOTHER_KEY"), "value_123")


if __name__ == "__main__":
    unittest.main()
