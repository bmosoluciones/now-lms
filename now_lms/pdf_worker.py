# SPDX-License-Identifier: Apache-2.0
"""Standalone entry point. Never import now_lms here, even indirectly."""

import json
import mimetypes
import os
import sys
from io import BytesIO
from pathlib import Path
from urllib.parse import unquote, urlsplit

from weasyprint import CSS, HTML
from weasyprint.urls import URLFetcher, URLFetcherResponse, URLFetchingError

ASSETS = {".css", ".png", ".jpg", ".jpeg", ".webp", ".svg", ".gif", ".woff", ".woff2", ".ttf", ".otf", ".ico", ".avif"}


class DocumentAssets(URLFetcher):
    """No network or file URLs. Resolve only this document's QR and public static assets."""

    def __init__(self, job):
        super().__init__(allowed_protocols=["data"])
        self.prefix = urlsplit(job["prefix"])
        self.root = Path(os.getenv("NOW_LMS_DATA_DIR") or Path(__file__).with_name("static")).resolve()
        self.qr = job["qr"]

    def fetch(self, url, headers=None):
        parts = urlsplit(url)
        if parts.scheme == "data":
            return super().fetch(url, headers)
        if self.qr and url == self.qr[0]:
            import qrcode

            image = BytesIO()
            qrcode.make(self.qr[1], box_size=4).save(image, format="PNG")
            image.seek(0)
            return URLFetcherResponse(url, image, {"Content-Type": "image/png"})
        if (parts.scheme, parts.netloc) != (self.prefix.scheme, self.prefix.netloc):
            raise URLFetchingError("External resource denied")
        if not parts.path.startswith(self.prefix.path):
            raise URLFetchingError("Not a public asset")
        relative = unquote(parts.path[len(self.prefix.path) :])
        path = (self.root / relative).resolve()
        if not path.is_relative_to(self.root) or path.suffix.lower() not in ASSETS or not path.is_file():
            raise URLFetchingError("Unknown resource")
        if path.is_relative_to(self.root / "files") and not path.is_relative_to(self.root / "files" / "public"):
            raise URLFetchingError("Private asset denied")
        mime = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        return URLFetcherResponse(url, path.open("rb"), {"Content-Type": mime})


def main():
    """Read one job, stream its PDF to the inherited output file and exit."""
    job = json.load(sys.stdin.buffer)
    assets = DocumentAssets(job)
    html = HTML(string=job["html"], base_url=job["base"], url_fetcher=assets)
    styles = [CSS(string=job["css"], base_url=job["base"], url_fetcher=assets)] if job["css"] else []
    html.write_pdf(target=sys.stdout.buffer, stylesheets=styles)


if __name__ == "__main__":
    main()
