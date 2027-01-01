# SPDX-License-Identifier: Apache-2.0
"""One short-lived renderer per host slot. Flask retains the request and authorization."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from flask import Response, abort, current_app, request, send_file, url_for

_WORKER = Path(__file__).with_name("pdf_worker.py")


@contextmanager
def _slot(deadline: float):
    """Coordinate independent WSGI processes via OS locks, released also on process exit."""
    uid = getattr(os, "getuid", lambda: "local")()
    directory = Path(tempfile.gettempdir()) / f"now-lms-pdf-{uid}"
    directory.mkdir(mode=0o700, exist_ok=True)
    if directory.is_symlink() or (os.name == "posix" and directory.stat().st_uid != uid):
        raise PermissionError("Unsafe PDF lock directory")
    limit = max(1, int(os.getenv("NOW_LMS_PDF_CONCURRENCY", "1")))
    while time.monotonic() < deadline:
        for index in range(limit):
            with (directory / f"{index}.lock").open("a+b") as handle:
                try:
                    if os.name == "nt":
                        import msvcrt

                        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    else:
                        import fcntl

                        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except (BlockingIOError, PermissionError):
                    continue
                yield
                return
        time.sleep(0.05)
    abort(503, description="PDF renderer busy")


def render_pdf(html: str, *, css: str = "", filename: str | None = None, qr: tuple[str, str] | None = None) -> Response:
    """Pass only the rendered document and its authorized resources to the isolated interpreter."""
    deadline = time.monotonic() + float(os.getenv("NOW_LMS_PDF_TIMEOUT", "90"))
    output = tempfile.TemporaryFile()
    try:
        with _slot(deadline):
            payload = {
                "html": html,
                "css": css or "",
                "base": request.url_root,
                "static": current_app.static_folder,
                "prefix": url_for("static", filename="", _external=True),
                "qr": qr,
            }
            subprocess.run(
                [sys.executable, "-I", str(_WORKER)],
                input=json.dumps(payload, ensure_ascii=False).encode(),
                stdout=output,
                check=True,
                timeout=max(0.01, deadline - time.monotonic()),
                env={
                    k: os.environ[k]
                    for k in (
                        "PATH",
                        "HOME",
                        "TMPDIR",
                        "LANG",
                        "SYSTEMROOT",
                        "FONTCONFIG_PATH",
                        "FONTCONFIG_FILE",
                        "XDG_CACHE_HOME",
                        "WEASYPRINT_DLL_DIRECTORIES",
                    )
                    if k in os.environ
                },
            )
        size = output.tell()
        output.seek(0)
        response = send_file(output, mimetype="application/pdf", as_attachment=bool(filename), download_name=filename)
        response.content_length = size
        response.cache_control.no_store = True
        return response
    except subprocess.TimeoutExpired:
        output.close()
        abort(504, description="PDF rendering timed out")
    except BaseException:
        output.close()
        raise
