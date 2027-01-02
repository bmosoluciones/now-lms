# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2025 - 2026 BMO Soluciones, S.A.

"""
NOW Learning Management System.

Gestión de certificados.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------------------
# Standard library
# ---------------------------------------------------------------------------------------
from io import BytesIO
from typing import Any

# ---------------------------------------------------------------------------------------
# Third-party libraries
# ---------------------------------------------------------------------------------------
from flask import Blueprint, abort, flash, make_response, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from jinja2 import Environment
from sqlalchemy.exc import OperationalError
from werkzeug.wrappers import Response

# ---------------------------------------------------------------------------------------
# Local resources
# ---------------------------------------------------------------------------------------
from now_lms.auth import perfil_requerido
from now_lms.config import DIRECTORIO_PLANTILLAS
from now_lms.db import (
    MAXIMO_RESULTADOS_EN_CONSULTA_PAGINADA,
    Certificacion,
    CertificacionPrograma,
    Certificado,
    Curso,
    MasterClassEnrollment,
    Programa,
    Usuario,
    database,
)
from now_lms.forms import CertificateForm, EmitCertificateForm
from now_lms.i18n import _
from now_lms.pdf import render_pdf

_CERTIFICATE_ENV = Environment(autoescape=True, cache_size=0)

# Template constants
TEMPLATE_EMITIR_CERTIFICADO = "learning/certificados/emitir_certificado.html"
CERTIFICATE_VIEW_ENDPOINT = "certificate.certificado"
HOME_ROUTE = "home.pagina_de_inicio"

# ---------------------------------------------------------------------------------------
# Gestión de certificados
# ---------------------------------------------------------------------------------------


certificate = Blueprint("certificate", __name__, template_folder=DIRECTORIO_PLANTILLAS)
VISTA_CERTIFICADOS = "certificate.certificados"


class CertificateHolder:
    """Read-only projection of `Usuario` for certificate templates.

    Certificate bodies are admin-authored Jinja stored in the database
    (`Certificado.html`) and rendered on routes that require no authentication, so
    anyone holding a certification ULID can trigger the render. Passing the `Usuario`
    ORM row into that context put every column within reach of the template -
    `correo_electronico`, `nacimiento`, `bio`, `tipo` - not just the name printed on
    the certificate.

    Only the fields a certificate legitimately prints are exposed. Jinja resolves an
    unknown attribute to `Undefined`, which renders as empty rather than raising, so a
    custom template that referenced a personal field degrades to a blank instead of
    breaking the page.

    Keep this list minimal. Anything added here becomes readable by an unauthenticated
    visitor with a certificate URL.
    """

    __slots__ = ("id", "nombre", "apellido")

    def __init__(self, usuario: Usuario) -> None:
        self.id = usuario.id
        self.nombre = usuario.nombre
        self.apellido = usuario.apellido

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"CertificateHolder(nombre={self.nombre!r}, apellido={self.apellido!r})"


@certificate.route("/certificate/list", methods=["GET"])
@login_required
@perfil_requerido("instructor")
def certificados() -> str:
    """Lista de certificados."""
    certificados_list = database.paginate(
        database.select(Certificado),
        page=request.args.get("page", default=1, type=int),
        max_per_page=MAXIMO_RESULTADOS_EN_CONSULTA_PAGINADA,
        count=True,
    )
    return render_template("learning/certificados/lista_certificados.html", consulta=certificados_list)


@certificate.route("/certificate/<ulid>/remove", methods=["GET"])
@login_required
@perfil_requerido("admin")
def certificate_remove(ulid: str) -> Response:
    """Elimina certificado."""
    row = database.session.execute(database.select(Certificado).filter_by(id=ulid)).first()
    if row is None:
        return redirect(url_for(VISTA_CERTIFICADOS))
    consulta = row[0]
    consulta.habilitado = False
    database.session.commit()
    return redirect(url_for(VISTA_CERTIFICADOS))


@certificate.route("/certificate/<ulid>/add", methods=["GET"])
@login_required
@perfil_requerido("admin")
def certificate_add(ulid: str) -> Response:
    """Elimina certificado."""
    row = database.session.execute(database.select(Certificado).filter_by(id=ulid)).first()
    if row is None:
        return redirect(url_for(VISTA_CERTIFICADOS))
    consulta = row[0]
    consulta.habilitado = True
    database.session.commit()
    return redirect(url_for(VISTA_CERTIFICADOS))


@certificate.route("/certificate/<ulid>/publish", methods=["GET"])
@login_required
@perfil_requerido("admin")
def certificate_publish(ulid: str) -> Response:
    """Elimina certificado."""
    row = database.session.execute(database.select(Certificado).filter_by(id=ulid)).first()
    if row is None:
        return redirect(url_for(VISTA_CERTIFICADOS))
    consulta = row[0]
    consulta.publico = True
    database.session.commit()
    return redirect(url_for(VISTA_CERTIFICADOS))


@certificate.route("/certificate/<ulid>/unpublish", methods=["GET"])
@login_required
@perfil_requerido("admin")
def certificate_unpublish(ulid: str) -> Response:
    """Elimina certificado."""
    row = database.session.execute(database.select(Certificado).filter_by(id=ulid)).first()
    if row is None:
        return redirect(url_for(VISTA_CERTIFICADOS))
    consulta = row[0]
    consulta.publico = False
    database.session.commit()
    return redirect(url_for(VISTA_CERTIFICADOS))


@certificate.route("/certificate/new", methods=["GET", "POST"])
@login_required
@perfil_requerido("admin")
def certificate_new() -> str | Response:
    """Nuevo certificado."""
    form = CertificateForm()
    if form.validate_on_submit() or request.method == "POST":
        certificado_obj = Certificado(
            titulo=form.titulo.data,
            descripcion=form.descripcion.data,
            habilitado=False,
            publico=False,
            usuario=current_user.usuario,
            html=form.html.data,
            css=form.css.data,
            tipo=form.tipo.data,
        )
        database.session.add(certificado_obj)
        try:
            database.session.commit()
            flash(_("Nuevo certificado creado correctamente."), "success")
        except OperationalError:
            database.session.rollback()
            flash(_("Hubo un error al crear el certificado."), "warning")
        return redirect(url_for(VISTA_CERTIFICADOS))

    return render_template("learning/certificados/nuevo_certificado.html", form=form)


@certificate.route("/certificate/<ulid>/edit", methods=["GET", "POST"])
@login_required
@perfil_requerido("admin")
def certificate_edit(ulid: str) -> str | Response:
    """Editar categoria."""
    certificado_result = database.session.execute(database.select(Certificado).filter_by(id=ulid)).first()
    if certificado_result is None:
        return redirect(url_for(VISTA_CERTIFICADOS))
    certificado_obj = certificado_result[0]
    form = CertificateForm(
        titulo=certificado_obj.titulo,
        descripcion=certificado_obj.descripcion,
        habilitado=certificado_obj.habilitado,
        publico=certificado_obj.publico,
        html=certificado_obj.html,
        css=certificado_obj.css,
        tipo=certificado_obj.tipo,
    )
    if form.validate_on_submit() or request.method == "POST":
        certificado_obj.titulo = form.titulo.data
        certificado_obj.descripcion = form.descripcion.data
        certificado_obj.publico = form.publico.data
        certificado_obj.habilitado = form.habilitado.data
        certificado_obj.html = form.html.data
        certificado_obj.css = form.css.data
        certificado_obj.tipo = form.tipo.data
        try:
            database.session.add(certificado_obj)
            database.session.commit()
            flash(_("Certificado editado correctamente."), "success")
        except OperationalError:
            flash(_("No se puedo editar el certificado."), "warning")
        return redirect(url_for(VISTA_CERTIFICADOS))

    return render_template("learning/certificados/editar_certificado.html", form=form)


def insert_style_in_html(template: str) -> str:
    """Insert CSS styles into HTML template."""
    html = template.html
    css = template.css

    if css:
        css = "<style>" + css + "</style>"
        return css + html
    return html


@certificate.route("/certificate/inspect/<ulid>/", methods=["GET"])
def certificate_inspect(ulid: str) -> str:
    """Inspect a certificate by its ULID."""
    row = database.session.execute(database.select(Certificado).filter_by(id=ulid)).first()
    if row is None:
        return "Certificate not found"
    consulta = row[0]

    return insert_style_in_html(consulta)


@certificate.route("/certificate/get_as_qr/<cert_id>/", methods=["GET"])
def certificacion_qr(cert_id: str) -> Response:
    """Generate QR code for certificate verification."""
    import qrcode

    url = url_for(CERTIFICATE_VIEW_ENDPOINT, ulid=cert_id, _external=True)
    qr = qrcode.make(url, box_size=4)

    buffer = BytesIO()
    qr.save(buffer, format="PNG")
    buffer.seek(0)

    response = make_response(buffer.getvalue())
    response.headers["Content-Disposition"] = "attachment; filename=QR.png"
    response.mimetype = "image/png"
    return response


@certificate.route("/certificate/certificate/<ulid>/", methods=["GET"])
def certificacion(ulid: str) -> str | Response:
    """Render a certificate based on certification ULID."""

    row = database.session.execute(database.select(Certificacion).filter_by(id=ulid)).first()
    if row is None:
        return redirect(url_for(HOME_ROUTE))
    certificacion_obj = row[0]

    row = database.session.execute(database.select(Certificado).filter_by(code=certificacion_obj.certificado)).first()
    if row is None:
        return redirect(url_for(HOME_ROUTE))
    certificado_obj = row[0]

    # Get course or master class information
    content = certificacion_obj.get_content_info()
    content_type = certificacion_obj.get_content_type()

    row = database.session.execute(database.select(Usuario).filter_by(usuario=certificacion_obj.usuario)).first()
    if row is None:
        return redirect(url_for(HOME_ROUTE))
    usuario = row[0]

    template = _CERTIFICATE_ENV.from_string(insert_style_in_html(certificado_obj))  # type: ignore[arg-type]

    # Create context with both curso and master_class for template compatibility
    context = {
        "usuario": CertificateHolder(usuario),
        "certificacion": certificacion_obj,
        "certificado": certificado_obj,
        "url_for": url_for,
        "content_type": content_type,
        "_": _,
    }

    if content_type == "course":
        context["curso"] = content
        context["master_class"] = None
    else:
        context["curso"] = content  # For backward compatibility with templates that expect 'curso'
        context["master_class"] = content

    return template.render(**context)


@certificate.route("/certificate/download/<ulid>/", methods=["GET"])
def certificate_serve_pdf(ulid: str) -> Response:
    """Editar categoria."""

    row = database.session.execute(database.select(Certificacion).filter_by(id=ulid)).first()
    if row is None:
        return redirect(url_for(HOME_ROUTE))
    certificacion_obj = row[0]

    row = database.session.execute(database.select(Certificado).filter_by(code=certificacion_obj.certificado)).first()
    if row is None:
        return redirect(url_for(HOME_ROUTE))
    certificado_obj = row[0]

    # Get course or master class information
    content = certificacion_obj.get_content_info()
    content_type = certificacion_obj.get_content_type()

    row = database.session.execute(database.select(Usuario).filter_by(usuario=certificacion_obj.usuario)).first()
    if row is None:
        return redirect(url_for(HOME_ROUTE))
    usuario = row[0]

    rtemplate = _CERTIFICATE_ENV.from_string(certificado_obj.html)  # type: ignore[arg-type]

    # Create context with both curso and master_class for template compatibility
    context = {
        "usuario": CertificateHolder(usuario),
        "certificacion": certificacion_obj,
        "certificado": certificado_obj,
        "url_for": url_for,
        "content_type": content_type,
        "_": _,
    }

    if content_type == "course":
        context["curso"] = content
        context["master_class"] = None
    else:
        context["curso"] = content  # For backward compatibility with templates that expect 'curso'
        context["master_class"] = content

    return render_pdf(
        rtemplate.render(**context),
        css=certificado_obj.css,
        qr=(
            url_for("certificate.certificacion_qr", cert_id=ulid, _external=True),
            url_for(CERTIFICATE_VIEW_ENDPOINT, ulid=ulid, _external=True),
        ),
    )


@certificate.route("/certificate/issued/list", methods=["GET"])
@login_required
def certificaciones() -> str:
    """Lista de certificaciones emitidas."""
    # Build query based on user role
    query = database.select(Certificacion)

    # Python 3.10+ - Use match statement instead of if-elif-else for role-based filtering
    match current_user.tipo:
        case "admin":
            # Admins can see all certificates
            pass  # No additional filtering needed
        case "instructor":
            # Instructors can see certificates for courses they own
            from now_lms.db import DocenteCurso

            # Modern SQLAlchemy 2.x query pattern following project query guide
            instructor_courses = (
                database.session.execute(
                    database.select(DocenteCurso.curso).filter(
                        DocenteCurso.usuario == current_user.usuario, DocenteCurso.vigente.is_(True)
                    )
                )
                .scalars()
                .all()
            )

            if instructor_courses:
                # Filter certificates for instructor's courses
                query = query.filter(Certificacion.curso.in_(instructor_courses))
            else:
                # Instructor has no courses, show empty list
                query = query.filter(Certificacion.id.is_(None))
        case "student":
            # Students can only see their own certificates
            query = query.filter(Certificacion.usuario == current_user.usuario)
        case _:
            # Other user types (like moderator) can only see their own certificates
            query = query.filter(Certificacion.usuario == current_user.usuario)

    certificados_list = database.paginate(
        query,
        page=request.args.get("page", default=1, type=int),
        max_per_page=MAXIMO_RESULTADOS_EN_CONSULTA_PAGINADA,
        count=True,
    )
    return render_template("learning/certificados/lista_certificaciones.html", consulta=certificados_list)


@certificate.route("/certificate/view/<ulid>", methods=["GET"])
def certificado(ulid: str) -> str:
    """Lista de certificaciones emitidas."""
    row = database.session.execute(database.select(Certificacion).filter_by(id=ulid)).first()
    if row is None:
        return "Certificate not found"
    certificacion_obj = row[0]

    row = database.session.execute(database.select(Certificado).filter_by(code=certificacion_obj.certificado)).first()
    if row is None:
        return "Certificate template not found"
    certificado_obj = row[0]

    # Get course or master class information
    content = certificacion_obj.get_content_info()
    content_type = certificacion_obj.get_content_type()

    row = database.session.execute(database.select(Usuario).filter_by(usuario=certificacion_obj.usuario)).first()
    if row is None:
        return "User not found"
    usuario = row[0]

    # Create context with both curso and master_class for template compatibility
    context = {
        "usuario": CertificateHolder(usuario),
        "certificacion": certificacion_obj,
        "certificado": certificado_obj,
        "content_type": content_type,
    }

    if content_type == "course":
        context["curso"] = content
        context["master_class"] = None
    else:
        context["curso"] = content  # For backward compatibility with templates that expect 'curso'
        context["master_class"] = content

    return render_template("learning/certificados/certificado.html", **context)


@certificate.route("/certificate/issue/<course_id>/<user>/<template>/", methods=["POST"])
@login_required
@perfil_requerido("instructor")
def certificacion_crear(course_id: str, user: str, template: str) -> Response:
    """Generar un nuevo certificado."""
    # Check if user meets all requirements including evaluations
    from now_lms.vistas.evaluation_helpers import can_user_receive_certificate

    can_receive, reason = can_user_receive_certificate(course_id, user)
    if not can_receive:
        flash(_("No se puede emitir el certificado: %(reason)s", reason=reason), "warning")
        return redirect(url_for("certificate.certificaciones"))

    # Calculate expiration date if required
    curso_obj = database.session.execute(database.select(Curso).filter_by(codigo=course_id)).scalar_one_or_none()
    expires_at = curso_obj.calculate_expiration_date() if curso_obj else None

    cert = Certificacion(usuario=user, curso=course_id, certificado=template, expires_at=expires_at)

    database.session.add(cert)
    database.session.commit()
    database.session.refresh(cert)

    return redirect(url_for(CERTIFICATE_VIEW_ENDPOINT, ulid=cert.id))


def _build_certificate_from_form(form: EmitCertificateForm) -> Certificacion | None:
    """Validate certificate prerequisites and build the pending model."""
    if form.content_type.data == "course":
        if not form.curso.data:
            flash(_("Por favor selecciona un curso."), "warning")
            return None
        from now_lms.vistas.evaluation_helpers import can_user_receive_certificate

        can_receive, reason = can_user_receive_certificate(form.curso.data, form.usuario.data)
        if not can_receive:
            flash(_("No se puede emitir el certificado: %(reason)s", reason=reason), "warning")
            return None
        curso_obj = database.session.execute(database.select(Curso).filter_by(codigo=form.curso.data)).scalar_one_or_none()
        return Certificacion(
            usuario=form.usuario.data,
            curso=form.curso.data,
            master_class_id=None,
            certificado=form.template.data,
            nota=form.nota.data,
            expires_at=curso_obj.calculate_expiration_date() if curso_obj else None,
        )

    if not form.master_class.data:
        flash(_("Por favor selecciona una clase magistral."), "warning")
        return None
    enrollment = database.session.execute(
        database.select(MasterClassEnrollment).filter_by(master_class_id=form.master_class.data, user_id=form.usuario.data)
    ).first()
    if not enrollment or not enrollment[0].is_confirmed:
        flash(_("El usuario debe estar inscrito y confirmado en la clase magistral."), "warning")
        return None
    return Certificacion(
        usuario=form.usuario.data,
        curso=None,
        master_class_id=form.master_class.data,
        certificado=form.template.data,
        nota=form.nota.data,
    )


@certificate.route("/certificate/release/", methods=["GET", "POST"])
@login_required
@perfil_requerido("instructor")
def certificacion_generar() -> str | Response:
    """Generar un nuevo certificado."""
    from now_lms.db.tools import (
        generate_cource_choices,
        generate_masterclass_choices,
        generate_template_choices,
        generate_user_choices,
    )

    form = EmitCertificateForm()

    form.usuario.choices = generate_user_choices()
    form.curso.choices = generate_cource_choices()
    form.master_class.choices = generate_masterclass_choices()
    form.template.choices = generate_template_choices()

    if form.validate_on_submit() or request.method == "POST":
        cert = _build_certificate_from_form(form)
        if cert is None:
            return render_template(TEMPLATE_EMITIR_CERTIFICADO, form=form)

        try:
            database.session.add(cert)
            database.session.commit()
            flash(_("Certificado generado correctamente."), "success")
            return redirect(url_for("certificate.certificaciones"))

        except OperationalError:
            flash(_("Hubo un error al crear la plantilla."), "warning")
            return redirect("/instructor")
    else:
        return render_template(TEMPLATE_EMITIR_CERTIFICADO, form=form)


# ---------------------------------------------------------------------------------------
# Program Certificate Routes
# ---------------------------------------------------------------------------------------


@certificate.route("/certificate/program/get_as_qr/<certificate_id>/", methods=["GET"])
def certificacion_programa_qr(certificate_id: str) -> Response:
    """Generate QR code for program certificate verification."""
    import qrcode

    url = url_for("certificate.certificacion_programa", ulid=certificate_id, _external=True)
    qr = qrcode.make(url, box_size=4)

    buffer = BytesIO()
    qr.save(buffer, format="PNG")
    buffer.seek(0)

    response = make_response(buffer.getvalue())
    response.headers["Content-Disposition"] = "attachment; filename=QR_programa.png"
    response.mimetype = "image/png"
    return response


class FakeCurso:
    def __init__(self, codigo, nombre):
        self.codigo = codigo
        self.nombre = nombre


class ExecuteResultWrapper:
    def __init__(self, fake_obj):
        self.fake_obj = fake_obj

    def scalar_one_or_none(self):
        return self.fake_obj

    def first(self):
        return self.fake_obj

    def scalars(self):
        return self


class SelectWrapper:
    def __init__(self, model, real_database):
        self.model = model
        self.real_database = real_database
        self.target_code = None

    def filter_by(self, **kwargs):
        self.target_code = kwargs.get("codigo")
        return self

    def filter(self, *args, **kwargs):
        return self


class SessionWrapper:
    def __init__(self, real_session, snapshot_dict):
        self.real_session = real_session
        self.snapshot_dict = snapshot_dict

    def execute(self, query_wrapper):
        if hasattr(query_wrapper, "target_code") and query_wrapper.target_code in self.snapshot_dict:
            course_name = self.snapshot_dict[query_wrapper.target_code]
            return ExecuteResultWrapper(FakeCurso(query_wrapper.target_code, course_name))
        try:
            return self.real_session.execute(query_wrapper)
        except Exception:
            return ExecuteResultWrapper(None)


class DatabaseSnapshotWrapper:
    def __init__(self, real_database, snapshot_dict):
        self.real_database = real_database
        self.snapshot_dict = snapshot_dict
        self.session = SessionWrapper(real_database.session, snapshot_dict)

    def select(self, model):
        return SelectWrapper(model, self.real_database)


@certificate.route("/certificate/program/view/<ulid>/", methods=["GET"])
def certificacion_programa(ulid: str) -> str:
    """View program certificate."""

    certificacion_programa_obj = database.session.execute(
        database.select(CertificacionPrograma).filter_by(id=ulid)
    ).scalar_one_or_none()

    if not certificacion_programa_obj:
        abort(404)

    certificado_obj = database.session.execute(
        database.select(Certificado).filter_by(code=certificacion_programa_obj.certificado)
    ).scalar_one_or_none()

    if not certificado_obj:
        abort(404)

    programa = database.session.execute(
        database.select(Programa).filter_by(id=certificacion_programa_obj.programa)
    ).scalar_one_or_none()

    if not programa:
        abort(404)

    usuario = database.session.execute(
        database.select(Usuario).filter_by(usuario=certificacion_programa_obj.usuario)
    ).scalar_one_or_none()

    if not usuario:
        abort(404)

    template = _CERTIFICATE_ENV.from_string(insert_style_in_html(certificado_obj))  # type: ignore

    db_ctx: Any = database
    if certificacion_programa_obj.cursos_snapshot:
        import json

        try:
            snapshot_dict = json.loads(certificacion_programa_obj.cursos_snapshot)
            if isinstance(snapshot_dict, dict):
                db_ctx = DatabaseSnapshotWrapper(database, snapshot_dict)
        except Exception:
            pass

    context = {
        "usuario": CertificateHolder(usuario),
        "certificacion_programa": certificacion_programa_obj,
        "certificado": certificado_obj,
        "programa": programa,
        "id": ulid,  # Keep backward compatibility for templates using id
        "url_for": url_for,
        "database": db_ctx,  # For accessing Curso model in template
        "_": _,
    }

    return template.render(**context)


@certificate.route("/certificate/program/download/<ulid>/", methods=["GET"])
def certificate_programa_serve_pdf(ulid: str) -> Any:
    """Download program certificate as PDF."""

    certificacion_programa_obj = database.session.execute(
        database.select(CertificacionPrograma).filter_by(id=ulid)
    ).scalar_one_or_none()

    if not certificacion_programa_obj:
        abort(404)

    certificado_obj = database.session.execute(
        database.select(Certificado).filter_by(code=certificacion_programa_obj.certificado)
    ).scalar_one_or_none()

    if not certificado_obj:
        abort(404)

    programa = database.session.execute(
        database.select(Programa).filter_by(id=certificacion_programa_obj.programa)
    ).scalar_one_or_none()

    if not programa:
        abort(404)

    usuario = database.session.execute(
        database.select(Usuario).filter_by(usuario=certificacion_programa_obj.usuario)
    ).scalar_one_or_none()

    if not usuario:
        abort(404)

    template = _CERTIFICATE_ENV.from_string(certificado_obj.html)  # type: ignore

    db_ctx: Any = database
    if certificacion_programa_obj.cursos_snapshot:
        import json

        try:
            snapshot_dict = json.loads(certificacion_programa_obj.cursos_snapshot)
            if isinstance(snapshot_dict, dict):
                db_ctx = DatabaseSnapshotWrapper(database, snapshot_dict)
        except Exception:
            pass

    context = {
        "usuario": CertificateHolder(usuario),
        "certificacion_programa": certificacion_programa_obj,
        "certificado": certificado_obj,
        "programa": programa,
        "url_for": url_for,
        "database": db_ctx,  # For accessing Curso model in template
        "_": _,
    }

    return render_pdf(
        template.render(**context),
        css=certificado_obj.css,
        qr=(
            url_for("certificate.certificacion_programa_qr", certificate_id=ulid, _external=True),
            url_for("certificate.certificacion_programa", ulid=ulid, _external=True),
        ),
    )
