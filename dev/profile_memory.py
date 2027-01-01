"""Linux-only synthetic benchmark. Run from the checkout root, outside production."""

import argparse
import concurrent.futures
import http.client
import json
import os
import platform
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import tracemalloc
from importlib.metadata import version
from pathlib import Path
from urllib.parse import urlencode

import psutil


def seed():
    from now_lms import initial_setup, lms_app
    from now_lms.auth import proteger_passwd
    from now_lms.db import (
        Certificacion,
        Certificado,
        Curso,
        CursoSeccion,
        CursoRecurso,
        EstudianteCurso,
        Evaluation,
        Usuario,
        Pago,
        database as db,
    )
    from now_lms.db.certificates_templates import CERTIFICADO_HORIZONTAL_CSS, CERTIFICADO_HORIZONTAL_HTML

    with lms_app.app_context():
        initial_setup()
        password = proteger_passwd(os.environ["ADMIN_PSWD"])
        users = [
            dict(
                usuario=f"test{i}",
                nombre="Ana",
                apellido=f"Torres {i}",
                tipo="student",
                activo=True,
                acceso=password,
                correo_electronico=f"u{i}@example.org",
                correo_electronico_verificado=True,
            )
            for i in range(2000)
        ]
        db.session.execute(db.insert(Usuario), users)
        db.session.add(
            Curso(
                codigo="RAM",
                nombre="Introducción al diseño",
                descripcion="Curso sintético",
                descripcion_corta="Prueba",
                estado="open",
                modalidad="self_paced",
                publico=True,
            )
        )
        db.session.add(
            Certificado(
                code="BENCH",
                titulo="Prueba",
                html=CERTIFICADO_HORIZONTAL_HTML,
                css=CERTIFICADO_HORIZONTAL_CSS,
                tipo="course",
                habilitado=True,
                publico=True,
                usuario="lms-admin",
                descripcion="PDF",
            )
        )
        db.session.commit()
        db.session.execute(db.insert(EstudianteCurso), [dict(usuario=u["usuario"], curso="RAM", vigente=True) for u in users])
        section = CursoSeccion(curso="RAM", nombre="Sección", descripcion="Prueba", indice=1)
        db.session.add(section)
        db.session.flush()
        directory = Path(lms_app.upload_set_config["files"].destination).resolve()
        assert directory.is_relative_to(Path.cwd())
        directory.mkdir(parents=True, exist_ok=True)
        with (directory / "large.pdf").open("wb") as attachment:
            attachment.truncate(8 * 1024 * 1024)
        db.session.add(
            CursoRecurso(
                id="ATT",
                curso="RAM",
                seccion=section.id,
                tipo="text",
                nombre="Archivo",
                descripcion="Adjunto",
                requerido="required",
                indice=1,
                publico=False,
                base_doc_url="files",
                doc="large.pdf",
            )
        )
        db.session.add(Evaluation(id="Q1", section_id=section.id, title="Examen"))
        db.session.add(Certificacion(id="01JRAM00000000000000000001", curso="RAM", usuario="test0", certificado="BENCH"))
        db.session.add(
            Pago(
                id="PAY",
                usuario="test0",
                curso="RAM",
                estado="completed",
                metodo="free",
                moneda="USD",
                monto=0,
                nombre="Ana",
                apellido="Torres",
                correo_electronico="u0@example.org",
            )
        )
        db.session.commit()


def create_app():
    from now_lms import lms_app
    from now_lms.db import database, Curso
    from flask import jsonify

    lms_app.config["WTF_CSRF_ENABLED"] = False

    @lms_app.get("/_profile")
    def profile():
        database.session.scalar(database.select(Curso.id).limit(1))
        info = [s for s in Path("/proc/self/status").read_text().splitlines() if s.startswith(("VmRSS", "VmHWM"))]
        return jsonify(info)

    return lms_app


def trace():
    tracemalloc.start()
    app = create_app()
    for name, route in [("import", None), ("ORM", "/_profile"), ("pdf", "/certificate/download/01JRAM00000000000000000001/")]:
        if route:
            res = app.test_client().get(route)
            assert res.status_code == 200
            res.close()
        print(name, tracemalloc.get_traced_memory(), flush=True)
        print(*tracemalloc.take_snapshot().statistics("filename")[:10], sep="\n", flush=True)


class LocalHTTP(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(120)
        self.sock.connect(self.host)


def benchmark(root, env, args):
    address = str(root / "bench.sock")
    pdf = "/certificate/download/01JRAM00000000000000000001/"
    rows = []
    start = time.perf_counter()
    cmd = [
        sys.executable,
        "-m",
        "gunicorn",
        "--bind",
        "unix:" + address,
        "--preload",
        "--workers",
        "2",
        "--threads",
        "2",
        "--timeout",
        "120",
        "-c",
        "bench_conf.py",
        "bench:create_app()",
    ]
    proc = subprocess.Popen(cmd, cwd=root, env=env, stdout=sys.stderr)
    master = psutil.Process(proc.pid)

    def measure():
        rss = pss = count = swap = 0
        for child in [master, *master.children(recursive=True)]:
            try:
                fields = Path(f"/proc/{child.pid}/smaps_rollup").read_text().splitlines()
                vals = {
                    line.split(":")[0]: int(line.split()[1])
                    for line in fields
                    if line.startswith(("Rss:", "Pss:", "SwapPss:"))
                }
                rss += vals["Rss"]
                pss += vals["Pss"]
                swap += vals.get("SwapPss", 0)
                count += 1
            except (OSError, KeyError):
                continue
        return rss, pss, pss + swap, count

    def call(path, cookie="", user=None):
        conn = LocalHTTP(address)
        headers = {"Host": "campus.example.org", "Cookie": cookie}
        data = None
        if user:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
            data = urlencode({"usuario": user, "acceso": env["ADMIN_PSWD"]})
        before = time.perf_counter()
        conn.request("POST" if user else "GET", path, body=data, headers=headers)
        response = conn.getresponse()
        if path.endswith("/files/ATT"):
            assert sum(map(len, iter(lambda: response.read(65536), b""))) == 8 * 1024 * 1024
            content = b""
        else:
            content = response.read()
        conn.close()
        assert response.status in ((200, 302, 303) if user else (200,)), (path, response.status, content[:80])
        if path == pdf or "receipt" in path:
            assert content.startswith(b"%PDF")
        return response.getheader("Set-Cookie", "").split(";")[0], content, (time.perf_counter() - before) * 1000

    def phase(name, path, cookie="", user=None, count=1, parallel=1):
        samples = []
        done = threading.Event()

        def sample():
            while not done.is_set():
                samples.append(measure())
                done.wait(0.02)

        thread = threading.Thread(target=sample)
        thread.start()
        try:
            with concurrent.futures.ThreadPoolExecutor(parallel) as pool:
                results = list(pool.map(lambda _: call(path, cookie, user), range(count)))
        finally:
            done.set()
            thread.join()
        time.sleep(0.3)
        stable = measure()
        peak = list(map(max, zip(*samples, stable)))
        elapsed = [round(r[2], 1) for r in results]
        rows.append([name, *stable[:3], *peak, elapsed])
        print(rows[-1], file=sys.stderr, flush=True)
        return results[0][:2]

    try:
        while not Path(address).exists() or len(master.children()) < 2:
            if proc.poll() is not None or time.perf_counter() - start > 90:
                raise RuntimeError("Gunicorn startup failed")
            time.sleep(0.03)
        time.sleep(0.3)
        rows.append(["boot", *measure()[:3], *measure(), [round((time.perf_counter() - start) * 1000)]])
        _, status = phase("orm", "/_profile")
        student, _ = phase("login", "/user/login", user="test0")
        phase("catalog", "/course/explore", student)
        phase("course", "/course/RAM/take", student)
        phase("quiz", "/evaluation/Q1/take", student)
        _, first = phase("first_pdf", pdf, student)
        args.pdf.write_bytes(first)
        phase("repeat", pdf, student, count=4)
        phase("parallel", pdf, student, count=4, parallel=4)
        phase("receipt", "/payments/receipt/PAY", student)
        admin, _ = phase("admin", "/user/login", user="lms-admin")
        phase("attachment", "/course/RAM/files/ATT", student)
        phase("roster", "/course/RAM/admin/enrollments", admin)
        print(
            json.dumps(
                dict(
                    sha=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
                    python=sys.version,
                    os=platform.platform(),
                    status=json.loads(status),
                    rows=rows,
                    dependencies={k: version(k) for k in ("gunicorn", "Flask", "WeasyPrint", "SQLAlchemy", "Pillow")},
                )
            )
        )
    finally:
        proc.terminate()
        proc.wait(timeout=90)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf", type=Path, default=Path("sample.pdf"))
    parser.add_argument("--trace", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        shutil.copytree("now_lms", root / "now_lms", ignore=shutil.ignore_patterns("__pycache__", "files", "*.db"))
        shutil.copyfile(__file__, root / "bench.py")
        (root / "bench_conf.py").write_text(
            "def when_ready(server):\n    from now_lms import session_config\n"
            "    hook = getattr(session_config, 'prepare_preloaded_app', None)\n    if hook: hook(server)\n"
            "def post_fork(server, worker):\n    from now_lms.session_config import reset_connections_after_fork\n"
            "    reset_connections_after_fork(server, worker)\n"
        )
        env = dict(
            PATH=os.environ["PATH"],
            HOME=td,
            TMPDIR=td,
            LOG_LEVEL="ERROR",
            PYTHONHASHSEED="0",
            DATABASE_URL="sqlite:///" + str(root / "bench.db"),
            SECRET_KEY=secrets.token_hex(32),
            ADMIN_PSWD=secrets.token_hex(16),
            PYTHONPATH=td,
            LANG="C.UTF-8",
        )
        subprocess.run([sys.executable, "-c", "import bench; bench.seed()"], cwd=root, env=env, check=True, stdout=sys.stderr)
        if args.trace:
            subprocess.run([sys.executable, "-c", "import bench; bench.trace()"], cwd=root, env=env, check=True)
        else:
            benchmark(root, env, args)


if __name__ == "__main__":
    main()
