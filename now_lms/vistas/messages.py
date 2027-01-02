# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2025 - 2026 BMO Soluciones, S.A.

"""
NOW Learning Management System.

Gestión del sistema de mensajería.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------------------
# Standard library
# ---------------------------------------------------------------------------------------
from dataclasses import dataclass
from datetime import datetime

# ---------------------------------------------------------------------------------------
# Third-party libraries
# ---------------------------------------------------------------------------------------
from flask import Blueprint, abort, flash, redirect, render_template, url_for
from flask_login import current_user, login_required
from sqlalchemy import func
from sqlalchemy.orm import joinedload
from werkzeug.wrappers import Response

# ---------------------------------------------------------------------------------------
# Local resources
# ---------------------------------------------------------------------------------------
from now_lms.auth import email_verificado_requerido, perfil_requerido
from now_lms.config import DIRECTORIO_PLANTILLAS
from now_lms.db import Curso, DocenteCurso, EstudianteCurso, Message, MessageThread, ModeradorCurso, Usuario, database, select
from now_lms.forms import MessageReplyForm, MessageReportForm, MessageThreadForm
from now_lms.i18n import _

# ---------------------------------------------------------------------------------------
# Interfaz de mensajes
# ---------------------------------------------------------------------------------------

# Route constants
ROUTE_MSG_VIEW_THREAD = "msg.view_thread"

# Template constants
TEMPLATE_STANDALONE_REPORT = "learning/mensajes/standalone_report.html"

msg = Blueprint("msg", __name__, template_folder=DIRECTORIO_PLANTILLAS)


@dataclass(slots=True)
class _PersonSummary:
    nombre: str | None
    apellido: str | None


@dataclass(slots=True)
class _CourseSummary:
    nombre: str | None


@dataclass(slots=True)
class _ThreadSummary:
    id: str
    course_id: str
    status: str
    timestamp: datetime
    student: _PersonSummary
    course: _CourseSummary
    first_message_preview: str | None
    message_count: int


def _thread_summary_select():
    """Project thread fields plus first-message preview and count in one query."""
    first_message = (
        select(func.substr(Message.content, 1, 100))
        .where(Message.thread_id == MessageThread.id)
        .order_by(Message.timestamp.asc(), Message.id.asc())
        .limit(1)
        .correlate(MessageThread)
        .scalar_subquery()
    )
    message_count = (
        select(func.count(Message.id))
        .where(Message.thread_id == MessageThread.id)
        .correlate(MessageThread)
        .scalar_subquery()
    )
    return (
        select(
            MessageThread.id,
            MessageThread.course_id,
            MessageThread.status,
            MessageThread.timestamp,
            Usuario.nombre,
            Usuario.apellido,
            Curso.nombre,
            first_message.label("first_message_preview"),
            message_count.label("message_count"),
        )
        .outerjoin(Usuario, MessageThread.student_id == Usuario.usuario)
        .outerjoin(Curso, MessageThread.course_id == Curso.codigo)
    )


def _load_thread_summaries(statement) -> list[_ThreadSummary]:
    """Execute a thread summary query ordered by newest thread first."""
    rows = database.session.execute(statement.order_by(MessageThread.timestamp.desc())).all()
    return [
        _ThreadSummary(
            id=thread_id,
            course_id=course_id,
            status=status,
            timestamp=timestamp,
            student=_PersonSummary(nombre, apellido),
            course=_CourseSummary(course_nombre),
            first_message_preview=first_message_preview,
            message_count=message_count or 0,
        )
        for (
            thread_id,
            course_id,
            status,
            timestamp,
            nombre,
            apellido,
            course_nombre,
            first_message_preview,
            message_count,
        ) in rows
    ]


def _get_course_codes_for_user(user) -> list[str]:
    """Get list of course codes the user has access to."""
    if user.tipo == "student":
        return list(
            database.session.execute(select(EstudianteCurso.curso).filter_by(usuario=user.usuario, vigente=True))
            .scalars()
            .all()
        )

    if user.tipo == "instructor":
        return list(
            database.session.execute(select(DocenteCurso.curso).filter_by(usuario=user.usuario, vigente=True))
            .scalars()
            .all()
        )

    if user.tipo == "moderator":
        return list(
            database.session.execute(select(ModeradorCurso.curso).filter_by(usuario=user.usuario, vigente=True))
            .scalars()
            .all()
        )

    return list(database.session.execute(select(Curso.codigo)).scalars().all())


def _get_accessible_messages(course_codes: list[str]) -> list[dict]:
    """Get formatted messages from threads in the given courses."""
    if not course_codes:
        return []

    rows = database.session.execute(
        select(
            Message.id,
            Message.content,
            Message.timestamp,
            Usuario.nombre,
            Usuario.apellido,
            Curso.nombre,
        )
        .join(MessageThread, Message.thread_id == MessageThread.id)
        .outerjoin(Usuario, Message.sender_id == Usuario.usuario)
        .outerjoin(Curso, MessageThread.course_id == Curso.codigo)
        .where(MessageThread.course_id.in_(course_codes))
        .order_by(Message.timestamp.asc(), Message.id.asc())
    ).all()

    accessible_messages = []
    for message_id, message_content, timestamp, nombre, apellido, course_name in rows:
        content = message_content[:100] + "..." if len(message_content) > 100 else message_content
        accessible_messages.append(
            {
                "id": message_id,
                "content": content,
                "sender": f"{nombre} {apellido}",
                "thread_title": _("Curso: %(name)s", name=course_name),
                "timestamp": timestamp.strftime("%d/%m/%Y %H:%M"),
            }
        )

    return accessible_messages


def check_course_access(course_code: str, user) -> bool:
    """Check if user has access to course messaging."""
    if user.tipo == "admin":
        return True

    if user.tipo == "student":
        return (
            database.session.execute(select(EstudianteCurso).filter_by(curso=course_code, usuario=user.usuario, vigente=True))
            .scalars()
            .first()
            is not None
        )

    if user.tipo == "instructor":
        return (
            database.session.execute(select(DocenteCurso).filter_by(curso=course_code, usuario=user.usuario, vigente=True))
            .scalars()
            .first()
            is not None
        )

    if user.tipo == "moderator":
        return (
            database.session.execute(select(ModeradorCurso).filter_by(curso=course_code, usuario=user.usuario, vigente=True))
            .scalars()
            .first()
            is not None
        )

    return False


def check_thread_access(thread, user) -> bool:
    """Check if user can access a specific thread."""
    if user.tipo == "admin":
        return True

    # Student can only access their own threads
    if user.tipo == "student":
        return thread.student_id == user.usuario

    # Instructors and moderators can access threads in their courses
    if user.tipo in ["instructor", "moderator"]:
        return check_course_access(thread.course_id, user)

    return False


@msg.route("/course/<course_code>/messages", methods=["GET"])
@login_required
def course_messages(course_code: str) -> str | Response:
    """List all message threads for a specific course."""
    if not check_course_access(course_code, current_user):
        return abort(403)

    # Get course info
    course = database.session.execute(select(Curso).filter_by(codigo=course_code)).scalars().first()
    if not course:
        return abort(404)

    # Build query based on user role
    statement = _thread_summary_select()
    if current_user.tipo == "student":
        # Students only see their own threads
        statement = statement.where(MessageThread.course_id == course_code, MessageThread.student_id == current_user.usuario)
    else:
        # Instructors, moderators, and admins see all threads in the course
        statement = statement.where(MessageThread.course_id == course_code)
    threads = _load_thread_summaries(statement)

    return render_template("learning/mensajes/course_messages.html", course=course, threads=threads)


@msg.route("/user/messages", methods=["GET"])
@login_required
def user_messages() -> str:
    """List all message threads for the current user across all courses."""
    if current_user.tipo == "student":
        # Students see their own threads
        statement = _thread_summary_select().where(MessageThread.student_id == current_user.usuario)
    else:
        # Instructors and moderators see threads from their courses
        match current_user.tipo:
            case "instructor":
                course_codes = list(
                    database.session.execute(
                        select(DocenteCurso.curso).filter_by(usuario=current_user.usuario, vigente=True)
                    )
                    .scalars()
                    .all()
                )
            case "moderator":
                course_codes = list(
                    database.session.execute(
                        select(ModeradorCurso.curso).filter_by(usuario=current_user.usuario, vigente=True)
                    )
                    .scalars()
                    .all()
                )
            case _:  # admin
                course_codes = list(database.session.execute(select(Curso.codigo)).scalars().all())

        statement = _thread_summary_select().where(MessageThread.course_id.in_(course_codes))

    threads = _load_thread_summaries(statement)
    return render_template("learning/mensajes/user_messages.html", threads=threads)


@msg.route("/course/<course_code>/messages/new", methods=["GET", "POST"])
@login_required
@perfil_requerido("student")
@email_verificado_requerido
def new_thread(course_code: str) -> str | Response:
    """Create a new message thread."""
    if not check_course_access(course_code, current_user):
        return abort(403)

    # Only students can create threads
    if current_user.tipo != "student":
        return abort(403)

    course = database.session.execute(select(Curso).filter_by(codigo=course_code)).scalars().first()
    if not course:
        return abort(404)

    form = MessageThreadForm()
    form.course_id.data = course_code

    if form.validate_on_submit():
        # Create new thread
        thread = MessageThread()
        thread.course_id = course_code
        thread.student_id = current_user.usuario
        thread.status = "open"

        database.session.add(thread)
        database.session.flush()  # Get the ID

        # Create first message
        message = Message()
        message.thread_id = thread.id
        message.sender_id = current_user.usuario
        message.content = f"**{form.subject.data}**\n\n{form.content.data}"

        database.session.add(message)
        database.session.commit()

        flash(_("Mensaje enviado correctamente."), "success")
        return redirect(url_for(ROUTE_MSG_VIEW_THREAD, thread_id=thread.id))

    return render_template("learning/mensajes/new_thread.html", form=form, course=course)


@msg.route("/thread/<thread_id>", methods=["GET"])
@login_required
def view_thread(thread_id: int) -> str | Response:
    """View a message thread and its messages."""
    thread = (
        database.session.execute(
            select(MessageThread)
            .options(joinedload(MessageThread.course), joinedload(MessageThread.student))  # type: ignore[arg-type]
            .filter_by(id=thread_id)
        )
        .unique()
        .scalars()
        .first()
    )
    if not thread:
        return abort(404)

    if not check_thread_access(thread, current_user):
        return abort(403)

    # Get all messages in the thread with their senders to avoid an N+1 query
    messages = (
        database.session.execute(
            select(Message)
            .options(joinedload(Message.sender))  # type: ignore[arg-type]
            .filter_by(thread_id=thread_id)
            .order_by(Message.timestamp.asc())
        )
        .unique()
        .scalars()
        .all()
    )

    # Mark messages as read for non-students
    if current_user.tipo != "student":
        for message in messages:
            if not message.read_at and message.sender_id != current_user.usuario:
                message.read_at = datetime.now()
        database.session.commit()

    # Create reply form
    reply_form = MessageReplyForm()
    reply_form.thread_id.data = thread_id

    # Create report form
    report_form = MessageReportForm()
    report_form.thread_id.data = thread_id

    return render_template(
        "learning/mensajes/view_thread.html",
        thread=thread,
        messages=messages,
        reply_form=reply_form,
        report_form=report_form,
    )


@msg.route("/thread/<thread_id>/reply", methods=["POST"])
@login_required
@email_verificado_requerido
def reply_to_thread(thread_id: int) -> str | Response:
    """Reply to a message thread."""
    thread = database.session.execute(select(MessageThread).filter_by(id=thread_id)).scalars().first()
    if not thread:
        return abort(404)

    if not check_thread_access(thread, current_user):
        return abort(403)

    # Check if thread is closed
    if thread.status == "closed":
        flash(_("No se puede responder a un hilo cerrado."), "error")
        return redirect(url_for(ROUTE_MSG_VIEW_THREAD, thread_id=thread_id))

    form = MessageReplyForm()

    if form.validate_on_submit():
        # Create reply message
        message = Message()
        message.thread_id = thread_id
        message.sender_id = current_user.usuario
        message.content = form.content.data

        database.session.add(message)
        database.session.commit()

        flash(_("Respuesta enviada correctamente."), "success")

    return redirect(url_for(ROUTE_MSG_VIEW_THREAD, thread_id=thread_id))


@msg.route("/thread/<thread_id>/status/<new_status>", methods=["GET"])
@login_required
def change_thread_status(thread_id: int, new_status: str) -> Response:
    """Change thread status."""
    thread = database.session.execute(select(MessageThread).filter_by(id=thread_id)).scalars().first()
    if not thread:
        return abort(404)

    if not check_thread_access(thread, current_user):
        return abort(403)

    # Check permissions for status changes
    if new_status == "fixed" and current_user.tipo != "student":
        return abort(403)

    if new_status == "closed" and current_user.tipo not in ["instructor", "moderator", "admin"]:
        return abort(403)

    # Validate status transitions
    valid_transitions = {"open": ["fixed", "closed"], "fixed": ["closed"], "closed": []}

    if new_status not in valid_transitions.get(thread.status, []):
        flash(_("Transición de estado no válida."), "error")
        return redirect(url_for(ROUTE_MSG_VIEW_THREAD, thread_id=thread_id))

    thread.status = new_status
    if new_status == "closed":
        thread.closed_at = datetime.now()

    database.session.commit()

    flash(_("Estado del hilo cambiado a {status}.").format(status=new_status), "success")
    return redirect(url_for(ROUTE_MSG_VIEW_THREAD, thread_id=thread_id))


@msg.route("/message/<message_id>/report", methods=["POST"])
@login_required
def report_message(message_id: int) -> Response:
    """Report a message."""
    message = database.session.execute(select(Message).filter_by(id=message_id)).scalars().first()
    if not message:
        return abort(404)

    thread = database.session.execute(select(MessageThread).filter_by(id=message.thread_id)).scalars().first()

    # For reporting, students should be able to report messages in any thread
    # within courses they have access to, not just their own threads
    if current_user.tipo == "student":
        if not check_course_access(thread.course_id, current_user):
            return abort(403)
    else:
        # For non-students, use the standard thread access check
        if not check_thread_access(thread, current_user):
            return abort(403)

    form = MessageReportForm()

    if form.validate_on_submit():
        message.is_reported = True
        message.reported_reason = form.reason.data

        database.session.commit()

        flash(_("Mensaje reportado correctamente."), "success")

    return redirect(url_for(ROUTE_MSG_VIEW_THREAD, thread_id=message.thread_id))


@msg.route("/admin/flagged-messages", methods=["GET"])
@login_required
@perfil_requerido("admin")
def admin_flagged_messages() -> str:
    """Admin view for flagged messages."""
    # Get all reported messages with their sender/thread context in one query
    flagged_messages = (
        database.session.execute(
            select(Message)
            .options(
                joinedload(Message.sender),  # type: ignore[arg-type]
                joinedload(Message.thread).joinedload(MessageThread.course),  # type: ignore[arg-type]
                joinedload(Message.thread).joinedload(MessageThread.student),  # type: ignore[arg-type]
            )
            .filter_by(is_reported=True)
            .order_by(Message.timestamp.desc())
        )
        .unique()
        .scalars()
        .all()
    )
    thread_ids = {message.thread_id for message in flagged_messages}
    thread_message_counts: dict[str, int] = {}
    if thread_ids:
        thread_message_counts = dict(
            iter(
                database.session.execute(
                    select(Message.thread_id, func.count(Message.id))
                    .where(Message.thread_id.in_(thread_ids))
                    .group_by(Message.thread_id)
                ).tuples()
            )
        )

    return render_template(
        "admin/flagged_messages.html",
        flagged_messages=flagged_messages,
        thread_message_counts=thread_message_counts,
    )


@msg.route("/admin/resolve-report/<message_id>", methods=["POST"])
@login_required
@perfil_requerido("admin")
def resolve_report(message_id: int) -> Response:
    """Mark a reported message as resolved."""
    from flask import jsonify

    message = database.session.execute(select(Message).filter_by(id=message_id)).scalars().first()
    if not message:
        return jsonify({"success": False, "message": _("Mensaje no encontrado")})

    message.is_reported = False
    message.reported_reason = None
    database.session.commit()

    return jsonify({"success": True, "message": _("Reporte resuelto")})


@msg.route("/message/report/", methods=["GET", "POST"])
@login_required
def standalone_report_message() -> str | Response:
    """Standalone page for reporting messages."""
    from flask import request

    course_codes = _get_course_codes_for_user(current_user)
    accessible_messages = _get_accessible_messages(course_codes)

    if request.method == "GET":
        return render_template(TEMPLATE_STANDALONE_REPORT, messages=accessible_messages)

    message_id = request.form.get("message_id")
    reason = request.form.get("reason")

    if not message_id or not reason:
        flash(_("Debe seleccionar un mensaje y proporcionar un motivo."), "error")
        return render_template(TEMPLATE_STANDALONE_REPORT, messages=accessible_messages)

    message = database.session.execute(select(Message).filter_by(id=message_id)).scalars().first()
    if not message:
        flash(_("Mensaje no encontrado."), "error")
        return render_template(TEMPLATE_STANDALONE_REPORT, messages=accessible_messages)

    thread = database.session.execute(select(MessageThread).filter_by(id=message.thread_id)).scalars().first()
    if not thread:
        flash(_("Hilo de conversación no encontrado."), "error")
        return render_template(TEMPLATE_STANDALONE_REPORT, messages=accessible_messages)

    has_access = (
        check_course_access(thread.course_id, current_user)
        if current_user.tipo == "student"
        else check_thread_access(thread, current_user)
    )
    if not has_access:
        return abort(403)

    message.is_reported = True
    message.reported_reason = reason
    database.session.commit()

    flash(_("Mensaje reportado correctamente. El administrador será notificado."), "success")
    return redirect(url_for("home.panel"))
