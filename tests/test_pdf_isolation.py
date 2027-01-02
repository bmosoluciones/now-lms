"""PDF access policy, deadline and slot recovery."""

import subprocess
import time

import pytest
from werkzeug.exceptions import GatewayTimeout, ServiceUnavailable


def test_document_assets(tmp_path, monkeypatch):
    from now_lms.pdf_worker import DocumentAssets, URLFetchingError

    root = tmp_path / "static"
    (root / "files").mkdir(parents=True)
    (root / "files/private.png").write_bytes(b"secret")
    (tmp_path / "other.png").write_bytes(b"secret")
    (root / "style.css").write_bytes(b"body{}")
    prefix = "https://campus.example/static/"
    monkeypatch.setenv("NOW_LMS_DATA_DIR", str(root))
    fetcher = DocumentAssets({"static": str(tmp_path), "prefix": prefix, "qr": None})
    assert fetcher.fetch(prefix + "style.css").read() == b"body{}"
    for url in (
        "file:///etc/passwd",
        "https://external.example/image.png",
        prefix + "%2e%2e/other.png",
        prefix + "files/private.png",
    ):
        with pytest.raises(URLFetchingError):
            fetcher.fetch(url)


def test_renderer_deadline_and_recovery(app, monkeypatch):
    from now_lms.pdf import _slot, render_pdf

    monkeypatch.setenv("NOW_LMS_PDF_CONCURRENCY", "1")
    monkeypatch.setenv("NOW_LMS_PDF_TIMEOUT", "0.1")
    with app.test_request_context("/"):
        with _slot(time.monotonic() + 1), pytest.raises(ServiceUnavailable):
            render_pdf("busy")

        def expire(*args, **kwargs):
            raise subprocess.TimeoutExpired("renderer", kwargs["timeout"])

        monkeypatch.setattr(subprocess, "run", expire)
        with pytest.raises(GatewayTimeout):
            render_pdf("timeout")
        with _slot(time.monotonic() + 1):
            pass
