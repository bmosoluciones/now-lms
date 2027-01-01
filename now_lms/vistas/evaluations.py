# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2025 - 2026 BMO Soluciones, S.A.

"""
NOW Learning Management System.

Evaluations management.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------------------
# Standard library
# ---------------------------------------------------------------------------------------
import json
from datetime import datetime

# ---------------------------------------------------------------------------------------
# Third-party libraries
# ---------------------------------------------------------------------------------------
from flask import Blueprint, abort, flash, has_request_context, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func
from werkzeug.wrappers import Response

# ---------------------------------------------------------------------------------------
# Local resources
# ---------------------------------------------------------------------------------------
from now_lms.auth import perfil_requerido
from now_lms.db import (
    Answer,
    Curso,
    CursoSeccion,
    EstudianteCurso,
    Evaluation,
    EvaluationAttempt,
    EvaluationReopenRequest,
    QuestionOption,
    database,
)
from now_lms.forms import EvaluationReopenRequestForm
from now_lms.i18n import _

# ---------------------------------------------------------------------------------------
# Blueprint definition
# ---------------------------------------------------------------------------------------

# <--------------------------------------------------------------------------> #
# Route constants
ROUTE_COURSE_TOMAR_CURSO = "course.tomar_curso"
EVALUATION_CREATED = _("Evaluación creada correctamente.")
EVALUATION_UPDATED = _("Evaluación actualizada correctamente.")
EVALUATION_DELETED = _("Evaluación eliminada correctamente.")
QUESTION_ADDED = _("Pregunta agregada correctamente.")
QUESTION_UPDATED = _("Pregunta actualizada correctamente.")
QUESTION_DELETED = _("Pregunta eliminada correctamente.")
EVALUATION_SUBMITTED = _("Evaluación enviada correctamente.")
REOPEN_REQUEST_SUBMITTED = _("Solicitud de reabrir evaluación enviada.")
REOPEN_REQUEST_APPROVED = _("Solicitud aprobada. El estudiante puede realizar un nuevo intento.")
REOPEN_REQUEST_REJECTED = _("Solicitud rechazada.")
NO_AUTHORIZED_MSG = _("No se encuentra autorizado a acceder al recurso solicitado.")

# <--------------------------------------------------------------------------> #
# Blueprint for evaluation management
evaluation = Blueprint("evaluation", __name__)


def can_user_access_evaluation(evaluation_obj, user) -> bool:
    """Check if user can access evaluation based on course payment status."""
    # Get the course from the section
    section = database.session.get(CursoSeccion, evaluation_obj.section_id)
    if not section:
        return False

    course_code = section.curso

    enrollment_query = database.select(EstudianteCurso).filter_by(
        curso=course_code, usuario=user.usuario, vigente=True
    )
    if has_request_context() and request.method == "POST":
        # Serialize submissions and reopen requests for this student, not the whole class.
        enrollment_query = enrollment_query.with_for_update()
    inscription = database.session.scalar(enrollment_query)
    if not inscription:
        return False

    course = database.session.execute(database.select(Curso).filter_by(codigo=course_code)).scalar_one_or_none()
    return bool(course and (not course.pagado or inscription.has_paid_access))


def is_evaluation_available(evaluation_obj) -> bool:
    """Check if evaluation is currently available."""
    if evaluation_obj.enabled is False:
        return False
    if evaluation_obj.available_until:
        return datetime.now() <= evaluation_obj.available_until
    return True


def get_user_attempts_count(evaluation_id: str, user_id: str) -> int:
    """Get the number of attempts a user has made for an evaluation."""
    result = database.session.execute(
        database.select(func.count(EvaluationAttempt.id)).filter_by(evaluation_id=evaluation_id, user_id=user_id)
    ).scalar()
    return result or 0


def attempt_limit(evaluation_obj, username: str) -> int | None:
    """Each approval grants one additional submission to the requesting student only."""
    if not evaluation_obj.max_attempts:
        return None
    approved = database.session.scalar(
        database.select(func.count(EvaluationReopenRequest.id)).filter_by(
            evaluation_id=evaluation_obj.id, user_id=username, status="approved"
        )
    )
    return evaluation_obj.max_attempts + approved


@evaluation.app_template_global()
def current_attempt_limit(evaluation_obj: Evaluation) -> int | None:
    """Use the same personal allowance in lesson navigation and on submission."""
    if not current_user.is_authenticated:
        return evaluation_obj.max_attempts
    return attempt_limit(evaluation_obj, current_user.usuario)


def can_user_attempt_evaluation(evaluation_obj, user) -> bool:
    """Check if user can attempt the evaluation."""
    if not can_user_access_evaluation(evaluation_obj, user):
        return False

    return _attempt_block_reason(evaluation_obj, user.usuario, attempt_limit(evaluation_obj, user.usuario)) is None


def _attempt_block_reason(evaluation_obj, username: str, limit: int | None) -> str | None:
    if evaluation_obj.enabled is False:
        return _("El docente ha pausado esta evaluación.")
    if not is_evaluation_available(evaluation_obj):
        return _("El plazo de esta evaluación ha vencido.")
    if limit and get_user_attempts_count(evaluation_obj.id, username) >= limit:
        return _("No puede realizar más intentos en esta evaluación.")
    return None


def _answer_is_correct(answer) -> bool:
    """Determine whether a submitted answer is correct."""
    if not answer.selected_option_ids:
        return False
    selected_ids = json.loads(answer.selected_option_ids)
    if answer.question.type == "boolean":
        if len(selected_ids) != 1:
            return False
        option = database.session.get(QuestionOption, selected_ids[0])
        return bool(option and option.is_correct)
    if answer.question.type == "multiple":
        correct_ids = {option.id for option in answer.question.options if option.is_correct}
        return set(selected_ids) == correct_ids
    return False


def calculate_score(attempt) -> float:
    """Calculate the score for an evaluation attempt."""
    total_questions = len(attempt.evaluation.questions)
    if total_questions == 0:
        return 0.0

    correct_answers = sum(_answer_is_correct(answer) for answer in attempt.answers)

    return (correct_answers / total_questions) * 100


def _resolve_option_ids(question, selected_values: list[str]) -> list[str]:
    """Resolve form values to option IDs based on question type."""
    option_ids: list[str] = []
    for value in selected_values:
        if question.type != "boolean":
            option_ids.append(value)
            continue
        option = (
            database.session.execute(database.select(QuestionOption).filter_by(question_id=question.id, text=value))
            .scalars()
            .first()
        )
        if option:
            option_ids.append(option.id)
    return option_ids


def _save_question_answers(attempt, evaluation_obj) -> None:
    """Process and save answers for all questions in an evaluation attempt."""
    for question in evaluation_obj.questions:
        answer_key = f"question_{question.id}"
        if answer_key not in request.form:
            continue
        selected_values = request.form.getlist(answer_key)
        selected_option_ids = _resolve_option_ids(question, selected_values)
        answer = Answer(
            attempt_id=attempt.id,
            question_id=question.id,
            selected_option_ids=json.dumps(selected_option_ids),
        )
        database.session.add(answer)


@evaluation.route("/evaluation/<evaluation_id>/take", methods=["GET", "POST"])
@login_required
@perfil_requerido("student")
def take_evaluation(evaluation_id: str) -> str | Response:
    """Take an evaluation."""
    eval_obj = database.session.get(Evaluation, evaluation_id)
    if not eval_obj:
        abort(404)

    if not can_user_access_evaluation(eval_obj, current_user):
        flash(_("No tiene acceso a esta evaluación."), "warning")
        abort(403)

    limit = attempt_limit(eval_obj, current_user.usuario)
    reason = _attempt_block_reason(eval_obj, current_user.usuario, limit)
    if reason:
        flash(reason, "warning")
        section = database.session.get(CursoSeccion, eval_obj.section_id)
        return redirect(url_for(ROUTE_COURSE_TOMAR_CURSO, course_code=section.curso))

    if request.method == "POST":
        attempt = EvaluationAttempt(evaluation_id=evaluation_id, user_id=current_user.usuario, started_at=datetime.now())
        database.session.add(attempt)
        database.session.flush()

        _save_question_answers(attempt, eval_obj)

        attempt.submitted_at = datetime.now()
        attempt.score = calculate_score(attempt)
        attempt.passed = attempt.score >= eval_obj.passing_score

        database.session.commit()

        if attempt.passed:
            section = database.session.get(CursoSeccion, eval_obj.section_id)
            if section:
                from now_lms.vistas.courses.helpers import _actualizar_avance_curso

                _actualizar_avance_curso(section.curso, current_user.usuario)

        flash(EVALUATION_SUBMITTED, "success")
        return redirect(url_for("evaluation.evaluation_result", attempt_id=attempt.id))

    return render_template("evaluations/take_evaluation.html", evaluation=eval_obj, max_attempts=limit)


@evaluation.route("/evaluation/attempt/<attempt_id>/result", methods=["GET"])
@login_required
@perfil_requerido("student")
def evaluation_result(attempt_id: str) -> str:
    """Show evaluation attempt result."""
    attempt = database.session.get(EvaluationAttempt, attempt_id)
    if not attempt:
        abort(404)

    # Check if user owns this attempt
    if attempt.user_id != current_user.usuario:
        abort(403)

    return render_template("evaluations/evaluation_result.html", attempt=attempt)


@evaluation.route("/evaluation/<evaluation_id>/request-reopen", methods=["GET", "POST"])
@login_required
@perfil_requerido("student")
def request_reopen(evaluation_id: str) -> str | Response:
    """Request to reopen an evaluation."""
    eval_obj = database.session.get(Evaluation, evaluation_id)
    if not eval_obj:
        abort(404)

    # Check if user can access this evaluation
    if not can_user_access_evaluation(eval_obj, current_user):
        abort(403)

    # Check if user has exhausted attempts and not passed
    attempts_count = get_user_attempts_count(evaluation_id, current_user.usuario)
    limit = attempt_limit(eval_obj, current_user.usuario)
    if not limit or attempts_count < limit:
        flash(_("Aún tiene intentos disponibles."), "info")
        section = database.session.get(CursoSeccion, eval_obj.section_id)
        return redirect(url_for(ROUTE_COURSE_TOMAR_CURSO, course_code=section.curso))

    # Check if user has passed any attempt
    passed_attempt = (
        database.session.execute(
            database.select(EvaluationAttempt).filter_by(
                evaluation_id=evaluation_id, user_id=current_user.usuario, passed=True
            )
        )
        .scalars()
        .first()
    )

    if passed_attempt:
        flash(_("Ya ha aprobado esta evaluación."), "info")
        section = database.session.get(CursoSeccion, eval_obj.section_id)
        return redirect(url_for(ROUTE_COURSE_TOMAR_CURSO, course_code=section.curso))

    form = EvaluationReopenRequestForm()

    if form.validate_on_submit():
        # Check if there's already a pending request
        existing_request = (
            database.session.execute(
                database.select(EvaluationReopenRequest).filter_by(
                    user_id=current_user.usuario, evaluation_id=evaluation_id, status="pending"
                )
            )
            .scalars()
            .first()
        )

        if existing_request:
            flash(_("Ya tiene una solicitud pendiente para esta evaluación."), "warning")
            section = database.session.get(CursoSeccion, eval_obj.section_id)
            return redirect(url_for(ROUTE_COURSE_TOMAR_CURSO, course_code=section.curso))

        reopen_request = EvaluationReopenRequest(
            user_id=current_user.usuario, evaluation_id=evaluation_id, justification_text=form.justification_text.data
        )

        database.session.add(reopen_request)
        database.session.commit()

        flash(REOPEN_REQUEST_SUBMITTED, "success")
        section = database.session.get(CursoSeccion, eval_obj.section_id)
        return redirect(url_for(ROUTE_COURSE_TOMAR_CURSO, course_code=section.curso))

    return render_template("evaluations/request_reopen.html", evaluation=eval_obj, form=form)
