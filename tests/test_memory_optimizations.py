# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2025 - 2026 BMO Soluciones, S.A.
"""Regresiones de las optimizaciones de memoria y arranque (issue #265).

Cubren:

* imports perezosos: ``import now_lms`` no debe cargar Flask-Alembic, Alembic, Mako,
  Pygments ni ``requests``; el facade de Alembic debe seguir exponiendo ``flask db``.
* límites de recursos: ``MAX_CONTENT_LENGTH``, opciones del pool de conexiones y
  lectura acotada de subtítulos VTT.
* proyecciones de columnas y agregados SQL en lugar de hidratar modelos completos
  (mensajes, instructor, programas, cursos y ``now_lms.db.tools``).
* respuestas de QR transmitidas sin duplicar el buffer en memoria.
"""

from __future__ import annotations

import io
import json
import os
import re
import subprocess
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from flask import get_flashed_messages

from now_lms.auth import proteger_passwd
from now_lms.config import DEFAULT_DB_POOL_RECYCLE, DEFAULT_MAX_CONTENT_LENGTH, parse_max_content_length
from now_lms.db import (
    Categoria,
    Certificado,
    Curso,
    CursoSeccion,
    DocenteCurso,
    EstudianteCurso,
    Etiqueta,
    Evaluation,
    EvaluationAttempt,
    MasterClass,
    Message,
    MessageThread,
    Programa,
    ProgramaCurso,
    Question,
    Usuario,
)
from now_lms.db.tools import (
    generate_category_choices,
    generate_cource_choices,
    generate_masterclass_choices,
    generate_tag_choices,
    generate_template_choices,
    generate_template_choices_program,
    generate_user_choices,
    get_all_records,
)

REPO_ROOT = Path(__file__).resolve().parents[1]

# Módulos pesados que ningún worker web necesita para atender una petición.
HEAVY_MODULES = (
    "flask_alembic",
    "alembic",
    "mako",
    "pygments",
    "requests",
    "urllib3",
    "charset_normalizer",
)

_CLEAN_ENV_VARS = (
    "NOW_LMS_MAX_CONTENT_LENGTH",
    "NOW_LMS_DB_POOL_SIZE",
    "NOW_LMS_DB_MAX_OVERFLOW",
    "NOW_LMS_DB_POOL_RECYCLE",
    "NOW_LMS_CONFIG",
)


def _run_snippet(snippet: str, extra_env: dict[str, str] | None = None) -> str:
    """Ejecuta un fragmento de Python en un proceso limpio y devuelve stdout."""
    env = os.environ.copy()
    env.update(
        {
            "CI": "True",
            "SECRET_KEY": "test-secret-key",
            "DATABASE_URL": "sqlite:///:memory:",
            "LOG_LEVEL": "ERROR",
        }
    )
    for name in _CLEAN_ENV_VARS:
        env.pop(name, None)
    if extra_env:
        env.update(extra_env)

    result = subprocess.run(
        [sys.executable, "-c", snippet],
        env=env,
        capture_output=True,
        text=True,
        timeout=600,
        cwd=str(REPO_ROOT),
        check=False,
    )
    assert result.returncode == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    return result.stdout


def _json_marker(stdout: str, marker: str):
    """Extrae el valor JSON impreso como ``MARKER=<json>``."""
    for line in stdout.splitlines():
        if line.startswith(f"{marker}="):
            return json.loads(line[len(marker) + 1 :])
    raise AssertionError(f"No se encontró el marcador {marker} en:\n{stdout}")


def _login(client, username: str) -> None:
    client.get("/user/logout")
    client.post("/user/login", data={"usuario": username, "acceso": "pass"})


# ---------------------------------------------------------------------------------------
# Prioridad 1 y 2: imports perezosos
# ---------------------------------------------------------------------------------------


def test_import_now_lms_does_not_load_heavy_modules():
    """``import now_lms`` no debe importar las dependencias de migración ni HTTP."""
    stdout = _run_snippet(
        "import json, sys\n"
        "import now_lms\n"
        f"print('HEAVY=' + json.dumps({{name: name in sys.modules for name in {list(HEAVY_MODULES)!r}}}))\n"
    )

    assert _json_marker(stdout, "HEAVY") == {name: False for name in HEAVY_MODULES}


def test_paypal_module_does_not_import_requests():
    """El módulo de PayPal solo importa ``requests`` cuando se usa."""
    stdout = _run_snippet(
        "import json, sys\n"
        "import now_lms.vistas.paypal as paypal\n"
        "print('REQUESTS=' + json.dumps('requests' in sys.modules))\n"
        "print('PROXY=' + json.dumps(type(paypal.requests).__name__))\n"
    )

    assert _json_marker(stdout, "REQUESTS") is False
    assert _json_marker(stdout, "PROXY") == "_LazyRequests"


def test_paypal_requests_proxy_supports_patching(app):
    """El proxy perezoso sigue siendo compatible con ``mock.patch``."""
    import requests as real_requests
    from now_lms.vistas import paypal as paypal_view

    assert paypal_view.requests.get is real_requests.get

    response = MagicMock(status_code=200, text="ok")
    with app.test_request_context():
        with patch("now_lms.vistas.paypal.requests.post", return_value=response) as mock_post:
            result = paypal_view.validate_paypal_configuration("client-id", "secret", sandbox=True)

    assert mock_post.call_count == 1
    assert result["valid"] is True
    # Al salir del patch el proxy debe volver a delegar en el módulo real.
    assert paypal_view.requests.post is real_requests.post


def test_alembic_facade_defers_extension_and_exposes_cli():
    """El facade registra la app sin importar Flask-Alembic y expone ``flask db``."""
    stdout = _run_snippet(
        "import json\n"
        "import now_lms\n"
        "from now_lms import create_app\n"
        "from now_lms.alembic_facade import LazyAlembic\n"
        "\n"
        "app = create_app(testing=True)\n"
        "print('FACADE=' + json.dumps(isinstance(now_lms.alembic, LazyAlembic)))\n"
        "print('REGISTERED=' + json.dumps(app.extensions['alembic'] is now_lms.alembic))\n"
        "runner = app.test_cli_runner()\n"
        "help_result = runner.invoke(app.cli, ['db', '--help'])\n"
        "print('HELP_EXIT=' + json.dumps(help_result.exit_code))\n"
        "print('HELP=' + json.dumps(help_result.output))\n"
        "with app.app_context():\n"
        "    print('CALLABLE=' + json.dumps(callable(now_lms.alembic.upgrade)))\n"
        "    print('REAL=' + json.dumps(app.extensions['alembic'] is not now_lms.alembic))\n"
    )

    assert _json_marker(stdout, "FACADE") is True
    assert _json_marker(stdout, "REGISTERED") is True
    assert _json_marker(stdout, "HELP_EXIT") == 0

    help_output = _json_marker(stdout, "HELP")
    for command in ("upgrade", "downgrade", "stamp"):
        assert command in help_output

    # El primer uso dentro de un app context instala la extensión real.
    assert _json_marker(stdout, "CALLABLE") is True
    assert _json_marker(stdout, "REAL") is True


# ---------------------------------------------------------------------------------------
# Prioridad 1: límites de recursos
# ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "value,expected",
    [
        (None, DEFAULT_MAX_CONTENT_LENGTH),
        ("1024", 1024),
        (" 2048 ", 2048),
        (4096, 4096),
        ("", DEFAULT_MAX_CONTENT_LENGTH),
        ("abc", DEFAULT_MAX_CONTENT_LENGTH),
        ("0", DEFAULT_MAX_CONTENT_LENGTH),
        ("-1", DEFAULT_MAX_CONTENT_LENGTH),
    ],
)
def test_parse_max_content_length(value, expected):
    """Valores inválidos o no positivos caen al límite seguro por defecto."""
    assert parse_max_content_length(value) == expected


def test_default_upload_limit_is_configured():
    """La configuración base siempre define un límite de subida positivo."""
    from now_lms.config import CONFIGURACION

    expected = parse_max_content_length(os.environ.get("NOW_LMS_MAX_CONTENT_LENGTH"))
    assert expected >= 1
    assert CONFIGURACION["MAX_CONTENT_LENGTH"] == expected


# Se carga `now_lms.config` sin ejecutar `now_lms/__init__.py` para no construir una
# aplicación (y por tanto un engine) con una URL de PostgreSQL/MySQL de prueba.
_POOL_SNIPPET = (
    "import importlib, json, sys, types\n"
    "from pathlib import Path\n"
    "pkg = types.ModuleType('now_lms')\n"
    "pkg.__path__ = [str(Path('now_lms').resolve())]\n"
    "sys.modules['now_lms'] = pkg\n"
    "config = importlib.import_module('now_lms.config')\n"
    "print('MCL=' + json.dumps(config.CONFIGURACION['MAX_CONTENT_LENGTH']))\n"
    "print('POOL=' + json.dumps(config.CONFIGURACION['SQLALCHEMY_ENGINE_OPTIONS']))\n"
)


def test_env_limits_are_applied():
    """Las variables de entorno se aplican al pool y al límite de subida."""
    stdout = _run_snippet(
        _POOL_SNIPPET,
        {
            "DATABASE_URL": "postgresql://user:pass@localhost:5432/nowlms",
            "NOW_LMS_MAX_CONTENT_LENGTH": "1048576",
            "NOW_LMS_DB_POOL_SIZE": "2",
            "NOW_LMS_DB_MAX_OVERFLOW": "1",
            "NOW_LMS_DB_POOL_RECYCLE": "600",
        },
    )

    assert _json_marker(stdout, "MCL") == 1048576
    pool = _json_marker(stdout, "POOL")
    assert pool["pool_size"] == 2
    assert pool["max_overflow"] == 1
    assert pool["pool_recycle"] == 600
    assert pool["pool_pre_ping"] is True


def test_invalid_env_limits_fall_back_to_defaults():
    """Valores inválidos no deben romper el arranque ni dejar el pool sin límites."""
    stdout = _run_snippet(
        _POOL_SNIPPET,
        {
            "DATABASE_URL": "postgresql://user:pass@localhost:5432/nowlms",
            "NOW_LMS_MAX_CONTENT_LENGTH": "nope",
            "NOW_LMS_DB_POOL_SIZE": "0",
            "NOW_LMS_DB_MAX_OVERFLOW": "-3",
            "NOW_LMS_DB_POOL_RECYCLE": "abc",
        },
    )

    assert _json_marker(stdout, "MCL") == DEFAULT_MAX_CONTENT_LENGTH
    pool = _json_marker(stdout, "POOL")
    assert pool["pool_size"] == 5
    assert pool["max_overflow"] == 10
    assert pool["pool_recycle"] == DEFAULT_DB_POOL_RECYCLE


def test_env_max_content_length_overrides_config_file(tmp_path):
    """La variable de entorno gana sobre el archivo de configuración."""
    config_file = tmp_path / "now-lms.conf"
    config_file.write_text("MAX_CONTENT_LENGTH = 1024\n", encoding="utf-8")

    snippet = (
        "import json\n"
        "from now_lms import create_app\n"
        "app = create_app(testing=True)\n"
        "print('MCL=' + json.dumps(app.config['MAX_CONTENT_LENGTH']))\n"
    )

    from_file = _run_snippet(snippet, {"NOW_LMS_CONFIG": str(config_file)})
    assert int(_json_marker(from_file, "MCL")) == 1024

    from_env = _run_snippet(
        snippet,
        {"NOW_LMS_CONFIG": str(config_file), "NOW_LMS_MAX_CONTENT_LENGTH": "2048"},
    )
    assert _json_marker(from_env, "MCL") == 2048


def test_vtt_reader_is_bounded(app):
    """La lectura de subtítulos VTT está acotada y avisa cuando se excede el límite."""
    from now_lms.vistas.courses.resources import MAX_VTT_CONTENT_BYTES, _read_vtt_content

    small = b"WEBVTT\n\n00:00.000 --> 00:00.500\nHola\n"
    with app.test_request_context(
        method="POST",
        data={"vtt_subtitle": (io.BytesIO(small), "sub.vtt")},
        content_type="multipart/form-data",
    ):
        assert _read_vtt_content("vtt_subtitle") == small.decode("utf-8")

    with app.test_request_context(
        method="POST",
        data={"vtt_subtitle": (io.BytesIO(b"x" * 16), "sub.txt")},
        content_type="multipart/form-data",
    ):
        assert _read_vtt_content("vtt_subtitle") is None

    oversized = b"x" * (MAX_VTT_CONTENT_BYTES + 1)
    with app.test_request_context(
        method="POST",
        data={"vtt_subtitle": (io.BytesIO(oversized), "sub.vtt")},
        content_type="multipart/form-data",
    ):
        assert _read_vtt_content("vtt_subtitle") is None
        flashed = [str(message) for message in get_flashed_messages()]

    assert any(f"{MAX_VTT_CONTENT_BYTES // (1024 * 1024)}MB" in message for message in flashed)


# ---------------------------------------------------------------------------------------
# Prioridad 3: proyecciones y agregados
# ---------------------------------------------------------------------------------------


@pytest.fixture
def tools_setup(app, db_session):
    """Datos mínimos para validar los generadores de opciones."""
    users = [
        Usuario(
            usuario="opt_user",
            acceso=proteger_passwd("pass"),
            nombre="Ana",
            apellido="Pérez",
            correo_electronico="opt_user@example.com",
            tipo="student",
            activo=True,
        ),
        Usuario(
            usuario="opt_bare",
            acceso=proteger_passwd("pass"),
            nombre="",
            apellido="",
            correo_electronico="opt_bare@example.com",
            tipo="instructor",
            activo=True,
        ),
    ]
    courses = [
        Curso(codigo="OPT1", nombre="Curso Uno", descripcion_corta="corta", descripcion="larga", estado="open"),
        Curso(codigo="OPT2", nombre="Curso Dos", descripcion_corta="corta", descripcion="larga", estado="draft"),
    ]
    category = Categoria(nombre="Categoría Uno", descripcion="desc")
    tag = Etiqueta(nombre="Etiqueta Uno", color="#ffffff")
    templates = [
        Certificado(code="TPL1", titulo="Plantilla curso", tipo="course", html="<p></p>"),
        Certificado(code="TPL2", titulo="Plantilla programa", tipo="program", html="<p></p>"),
    ]
    db_session.add_all([*users, *courses, category, tag, *templates])
    db_session.commit()

    master_class = MasterClass(
        title="Masterclass Uno",
        slug="masterclass-uno",
        description_public="desc",
        date=date(2026, 1, 1),
        start_time=time(10, 0),
        end_time=time(11, 0),
        platform_name="Zoom",
        platform_url="https://example.org/zoom",
        instructor_id="opt_bare",
    )
    db_session.add(master_class)
    db_session.commit()

    return {"category": category, "tag": tag, "master_class": master_class}


def test_choice_generators_use_column_projections(app, db_session, tools_setup):
    """Los generadores devuelven tuplas planas sin hidratar modelos."""
    user_choices = dict(generate_user_choices())
    assert user_choices["opt_user"] == "Ana Pérez"
    assert user_choices["opt_bare"] == "opt_bare"
    assert all(isinstance(usuario, str) for usuario, _ in generate_user_choices())

    course_choices = dict(generate_cource_choices())
    assert course_choices["OPT1"] == "Curso Uno"
    assert course_choices["OPT2"] == "Curso Dos"

    assert dict(generate_masterclass_choices()) == {tools_setup["master_class"].id: "Masterclass Uno"}

    assert ("TPL1", "Plantilla curso") in generate_template_choices()
    assert all(code != "TPL2" for code, _ in generate_template_choices())
    assert ("TPL2", "Plantilla programa") in generate_template_choices_program()
    assert all(code != "TPL1" for code, _ in generate_template_choices_program())

    category_choices = generate_category_choices()
    assert category_choices[0][0] == ""
    assert (tools_setup["category"].id, "Categoría Uno") in category_choices

    assert dict(generate_tag_choices()) == {tools_setup["tag"].id: "Etiqueta Uno"}


def test_get_all_records_validates_filters(app, db_session, tools_setup):
    """``get_all_records`` ignora filtros inexistentes y devuelve ``None`` si el modelo no existe."""
    students = get_all_records("Usuario", {"tipo": "student"})
    assert students is not None
    assert all(usuario.tipo == "student" for usuario in students)
    assert "opt_user" in {usuario.usuario for usuario in students}

    unfiltered = get_all_records("Usuario", {"columna_inexistente": "valor"})
    assert unfiltered is not None
    assert {"opt_user", "opt_bare"}.issubset({usuario.usuario for usuario in unfiltered})

    assert get_all_records("ModeloInexistente") is None


@pytest.fixture
def messages_setup(app, db_session):
    """Usuarios, curso e hilos para validar las proyecciones de mensajería."""
    instructor = Usuario(
        usuario="msg_inst",
        acceso=proteger_passwd("pass"),
        nombre="Instructora",
        apellido="Apellido",
        correo_electronico="msg_inst@example.com",
        tipo="instructor",
        activo=True,
    )
    student = Usuario(
        usuario="msg_stud",
        acceso=proteger_passwd("pass"),
        nombre="Estudiante",
        apellido="Apellido",
        correo_electronico="msg_stud@example.com",
        tipo="student",
        activo=True,
        correo_electronico_verificado=True,
    )
    admin = Usuario(
        usuario="msg_admin",
        acceso=proteger_passwd("pass"),
        nombre="Admin",
        apellido="Apellido",
        correo_electronico="msg_admin@example.com",
        tipo="admin",
        activo=True,
    )
    curso = Curso(
        codigo="MSG265",
        nombre="Curso Mensajes",
        descripcion_corta="corta",
        descripcion="larga",
        estado="open",
    )
    db_session.add_all([instructor, student, admin, curso])
    db_session.commit()

    db_session.add_all(
        [
            DocenteCurso(usuario="msg_inst", curso="MSG265", vigente=True),
            EstudianteCurso(usuario="msg_stud", curso="MSG265", vigente=True),
        ]
    )
    db_session.commit()

    thread = MessageThread(course_id="MSG265", student_id="msg_stud", status="open")
    long_thread = MessageThread(course_id="MSG265", student_id="msg_stud", status="open")
    db_session.add_all([thread, long_thread])
    db_session.commit()

    first = Message(
        thread_id=thread.id,
        sender_id="msg_stud",
        content="Primera línea\nsegunda línea",
        timestamp=datetime(2026, 1, 1, 10, 0, 0),
    )
    second = Message(
        thread_id=thread.id,
        sender_id="msg_inst",
        content="Respuesta del instructor",
        timestamp=datetime(2026, 1, 1, 11, 0, 0),
    )
    long_message = Message(
        thread_id=long_thread.id,
        sender_id="msg_stud",
        content="y" * 250,
        timestamp=datetime(2026, 1, 1, 12, 0, 0),
    )
    db_session.add_all([first, second, long_message])
    db_session.commit()

    return {"thread": thread, "long_thread": long_thread, "first": first, "curso": curso}


def test_thread_summaries_project_preview_and_count(app, db_session, messages_setup):
    """El resumen de hilos trae preview y conteo sin cargar los mensajes."""
    from now_lms.vistas.messages import _load_thread_summaries, _thread_summary_select

    summaries = {
        summary.id: summary
        for summary in _load_thread_summaries(
            _thread_summary_select().where(MessageThread.course_id == "MSG265")
        )
    }

    assert set(summaries) == {messages_setup["thread"].id, messages_setup["long_thread"].id}

    with_messages = summaries[messages_setup["thread"].id]
    assert with_messages.message_count == 2
    assert with_messages.first_message_preview.startswith("Primera línea")
    assert with_messages.student.nombre == "Estudiante"
    assert with_messages.course.nombre == "Curso Mensajes"
    assert with_messages.status == "open"

    # El preview se recorta en SQL a 100 caracteres.
    truncated = summaries[messages_setup["long_thread"].id]
    assert truncated.message_count == 1
    assert truncated.first_message_preview == "y" * 100


def test_accessible_messages_use_single_projection(app, db_session, messages_setup):
    """Los mensajes accesibles se obtienen en una sola consulta con remitente y curso."""
    from now_lms.vistas.messages import _get_accessible_messages

    messages = _get_accessible_messages(["MSG265"])

    assert [message["content"] for message in messages] == [
        "Primera línea\nsegunda línea",
        "Respuesta del instructor",
        "y" * 100 + "...",
    ]
    assert messages[0]["sender"] == "Estudiante Apellido"
    assert "Curso Mensajes" in messages[0]["thread_title"]
    assert messages[0]["timestamp"] == "01/01/2026 10:00"

    assert _get_accessible_messages([]) == []


def test_message_routes_render_projected_summaries(client, db_session, messages_setup):
    """Las vistas de hilos siguen mostrando preview, autor y conteo."""
    _login(client, "msg_inst")

    course_response = client.get("/course/MSG265/messages")
    assert course_response.status_code == 200
    course_body = course_response.get_data(as_text=True)
    assert "Primera línea" in course_body
    assert "Estudiante" in course_body

    user_response = client.get("/user/messages")
    assert user_response.status_code == 200
    assert "Primera línea" in user_response.get_data(as_text=True)


def test_flagged_messages_counts_come_from_aggregate(client, db_session, messages_setup):
    """La vista de mensajes reportados calcula el total del hilo con un agregado."""
    from now_lms.vistas import messages as messages_view

    first = messages_setup["first"]
    first.is_reported = True
    db_session.commit()

    captured: dict[str, object] = {}
    real_render = messages_view.render_template

    def capturing_render(template_name, **context):
        captured.update(context)
        return real_render(template_name, **context)

    _login(client, "msg_admin")
    with patch("now_lms.vistas.messages.render_template", side_effect=capturing_render):
        response = client.get("/admin/flagged-messages")

    assert response.status_code == 200
    assert "Primera línea" in response.get_data(as_text=True)
    assert captured["thread_message_counts"] == {messages_setup["thread"].id: 2}


@pytest.fixture
def instructor_setup(app, db_session):
    """Instructor, curso, sección y evaluación para validar agregados."""
    instructor = Usuario(
        usuario="inst_265",
        acceso=proteger_passwd("pass"),
        nombre="Instructor",
        apellido="Apellido",
        correo_electronico="inst_265@example.com",
        tipo="instructor",
        activo=True,
    )
    student = Usuario(
        usuario="stud_265",
        acceso=proteger_passwd("pass"),
        nombre="Estudiante",
        apellido="Apellido",
        correo_electronico="stud_265@example.com",
        tipo="student",
        activo=True,
    )
    curso = Curso(
        codigo="C265",
        nombre="Curso 265",
        descripcion_corta="corta",
        descripcion="larga",
        estado="open",
    )
    db_session.add_all([instructor, student, curso])
    db_session.commit()

    db_session.add(DocenteCurso(usuario="inst_265", curso="C265", vigente=True))
    db_session.add(EstudianteCurso(usuario="stud_265", curso="C265", vigente=True))
    db_session.commit()

    section = CursoSeccion(curso="C265", nombre="Sección 1", descripcion="desc", indice=1)
    db_session.add(section)
    db_session.commit()

    evaluation = Evaluation(
        section_id=section.id,
        title="Evaluación 265",
        description="desc",
        is_exam=True,
        passing_score=60.0,
        max_attempts=20,
        creado_por="inst_265",
    )
    db_session.add(evaluation)
    db_session.commit()

    questions = [
        Question(evaluation_id=evaluation.id, type="multiple", text=f"Pregunta {index}", order=index, creado_por="inst_265")
        for index in (1, 2)
    ]
    db_session.add_all(questions)
    db_session.commit()

    return {"evaluation": evaluation, "section": section, "student": student}


def test_evaluation_results_uses_sql_aggregates(client, db_session, instructor_setup):
    """Las estadísticas se calculan en SQL y la tabla se limita a 10 intentos."""
    evaluation = instructor_setup["evaluation"]
    base = datetime(2026, 2, 1, 8, 0, 0)

    submitted_strings = []
    for index in range(12):
        submitted_at = base + timedelta(minutes=index)
        submitted_strings.append(submitted_at.strftime("%d/%m/%Y %H:%M"))
        db_session.add(
            EvaluationAttempt(
                evaluation_id=evaluation.id,
                user_id="stud_265",
                score=float(index),
                passed=index % 2 == 0,
                submitted_at=submitted_at,
                was_late=False,
            )
        )
    for _ in range(2):
        db_session.add(EvaluationAttempt(evaluation_id=evaluation.id, user_id="stud_265"))
    db_session.commit()

    _login(client, "inst_265")
    response = client.get(f"/instructor/evaluations/{evaluation.id}/results")
    assert response.status_code == 200
    body = response.get_data(as_text=True)

    # 14 intentos totales, 12 completados, 6 aprobados (50%), promedio 66/12 = 5.5
    assert "50.0%" in body
    assert "5.5%" in body
    assert "Mostrando los 10 intentos más recientes de 12" in body

    rendered_rows = sum(1 for value in submitted_strings if value in body)
    assert rendered_rows == 10


def test_evaluations_list_shows_projected_question_count(client, db_session, instructor_setup):
    """El listado de evaluaciones usa el conteo agregado de preguntas."""
    _login(client, "inst_265")

    response = client.get("/instructor/evaluations")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Evaluación 265" in body
    assert re.search(r'badge bg-secondary">\s*2\s*<', body)


def test_program_course_management_renders_projected_courses(client, db_session):
    """La gestión de cursos del programa muestra nombre y código proyectados."""
    admin = Usuario(
        usuario="admin_265",
        acceso=proteger_passwd("pass"),
        nombre="Admin",
        apellido="Apellido",
        correo_electronico="admin_265@example.com",
        tipo="admin",
        activo=True,
    )
    curso = Curso(
        codigo="PC265",
        nombre="Curso del Programa",
        descripcion_corta="corta",
        descripcion="larga",
        estado="open",
    )
    programa = Programa(codigo="PROG265", nombre="Programa 265", descripcion="desc", creado_por="admin_265")
    db_session.add_all([admin, curso, programa])
    db_session.commit()

    db_session.add(ProgramaCurso(programa="PROG265", curso="PC265"))
    db_session.commit()

    _login(client, "admin_265")
    response = client.get("/program/PROG265/courses/manage")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Curso del Programa" in body
    assert "PC265" in body


def test_my_courses_renders_projected_columns(client, db_session):
    """``my_courses`` sigue renderizando las columnas proyectadas."""
    student = Usuario(
        usuario="stud_my265",
        acceso=proteger_passwd("pass"),
        nombre="Estudiante",
        apellido="Apellido",
        correo_electronico="stud_my265@example.com",
        tipo="student",
        activo=True,
    )
    curso = Curso(
        codigo="MY265",
        nombre="Curso Mis Cursos",
        descripcion_corta="Descripción corta visible",
        descripcion="larga",
        nivel="beginner",
        estado="open",
        publico=True,
    )
    db_session.add_all([student, curso])
    db_session.commit()

    db_session.add(EstudianteCurso(usuario="stud_my265", curso="MY265", vigente=True))
    db_session.commit()

    _login(client, "stud_my265")
    response = client.get("/my_courses")

    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Curso Mis Cursos" in body
    assert "Descripción corta visible" in body
    assert "MY265" in body


@pytest.mark.parametrize(
    "path,filename",
    [
        ("/certificate/get_as_qr/test-id/", "QR.png"),
        ("/certificate/program/get_as_qr/test-id/", "QR_programa.png"),
    ],
)
def test_qr_responses_stream_png_attachment(client, path, filename):
    """Los QR se transmiten como adjunto PNG sin duplicar el buffer."""
    response = client.get(path)

    assert response.status_code == 200
    assert response.mimetype == "image/png"
    assert response.data.startswith(b"\x89PNG")

    disposition = response.headers.get("Content-Disposition", "")
    assert "attachment" in disposition
    assert filename in disposition
