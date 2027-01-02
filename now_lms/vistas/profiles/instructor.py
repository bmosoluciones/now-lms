# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2025 - 2026 BMO Soluciones, S.A.

"""Instructor profile views for NOW LMS."""

from __future__ import annotations

# ---------------------------------------------------------------------------------------
# Standard library
# ---------------------------------------------------------------------------------------
from datetime import datetime

# ---------------------------------------------------------------------------------------
# Third-party libraries
# ---------------------------------------------------------------------------------------
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from flask_wtf import FlaskForm
from sqlalchemy import and_, case, delete, func
from sqlalchemy.exc import ArgumentError, OperationalError
from sqlalchemy.orm import joinedload, load_only
from werkzeug.wrappers import Response

# ---------------------------------------------------------------------------------------
# Local resources
# ---------------------------------------------------------------------------------------
from now_lms.auth import perfil_requerido
from now_lms.cache import cache, cache_key_with_auth_state
from now_lms.calendar_utils import update_evaluation_events
from now_lms.config import DIRECTORIO_PLANTILLAS
from now_lms.db import (
    MAXIMO_RESULTADOS_EN_CONSULTA_PAGINADA,
    Curso,
    CursoSeccion,
    DocenteCurso,
    EstudianteCurso,
    Evaluation,
    EvaluationAttempt,
    EvaluationReopenRequest,
    Question,
    QuestionOption,
    Usuario,
    UsuarioGrupo,
    UsuarioGrupoMiembro,
    database,
    select,
)
from now_lms.forms import EvaluationForm, QuestionForm
from now_lms.i18n import _

# Route constants
ROUTE_INSTRUCTOR_PROFILE_CURSOS = "instructor_profile.cursos"
ROUTE_INSTRUCTOR_PROFILE_EVALUACIONES_LISTA = "instructor_profile.evaluaciones_lista"
ROUTE_INSTRUCTOR_EDIT_EVALUATION = "instructor_profile.edit_evaluation"

# Message constants
MESSAGE_EVALUACION_NO_ENCONTRADA = _("Evaluación no encontrada.")
MESSAGE_PREGUNTA_NO_ENCONTRADA = _("Pregunta no encontrada.")

instructor_profile = Blueprint("instructor_profile", __name__, template_folder=DIRECTORIO_PLANTILLAS)


@instructor_profile.route("/instructor", methods=["GET"])
@login_required
@perfil_requerido("instructor")
def pagina_instructor() -> str:
    """Perfil de usuario instructor."""
    # Get instructor statistics
    created_courses = (
        database.session.execute(
            select(func.count(Curso.id)).join(DocenteCurso).filter(DocenteCurso.usuario == current_user.usuario)
        ).scalar()
        or 0
    )

    # Get enrolled students across all instructor courses
    enrolled_students = (
        database.session.execute(
            select(func.count(Usuario.id.distinct()))
            .select_from(Usuario)
            .join(EstudianteCurso, Usuario.usuario == EstudianteCurso.usuario)
            .join(Curso, EstudianteCurso.curso == Curso.codigo)
            .join(DocenteCurso, Curso.codigo == DocenteCurso.curso)
            .filter(DocenteCurso.usuario == current_user.usuario)
        ).scalar()
        or 0
    )

    # Get evaluations created by instructor (through course sections)
    created_evaluations = (
        database.session.execute(
            select(func.count(Evaluation.id))
            .join(CursoSeccion, Evaluation.section_id == CursoSeccion.id)
            .join(Curso, CursoSeccion.curso == Curso.codigo)
            .join(DocenteCurso, Curso.codigo == DocenteCurso.curso)
            .filter(DocenteCurso.usuario == current_user.usuario)
        ).scalar()
        or 0
    )

    # Get recent courses by this instructor (for display)
    cursos_por_fecha = (
        database.session.execute(
            select(Curso)
            .join(DocenteCurso)
            .filter(DocenteCurso.usuario == current_user.usuario)
            .order_by(Curso.creado.desc())
            .limit(5)
        )
        .scalars()
        .all()
    )

    return render_template(
        "perfiles/instructor.html",
        created_courses=created_courses,
        enrolled_students=enrolled_students,
        created_evaluations=created_evaluations,
        cursos_por_fecha=cursos_por_fecha,
    )


@instructor_profile.route("/instructor/courses_list", methods=["GET"])
@login_required
@perfil_requerido("instructor")
def cursos() -> str:
    """Lista de cursos disponibles en el sistema."""
    if current_user.tipo == "admin":
        consulta_cursos = database.paginate(
            database.select(Curso),
            page=request.args.get("page", default=1, type=int),
            max_per_page=MAXIMO_RESULTADOS_EN_CONSULTA_PAGINADA,
            count=True,
        )
    else:
        try:
            consulta_cursos = database.paginate(
                database.select(Curso).join(DocenteCurso).filter(DocenteCurso.usuario == current_user.usuario),
                page=request.args.get("page", default=1, type=int),
                max_per_page=MAXIMO_RESULTADOS_EN_CONSULTA_PAGINADA,
                count=True,
            )

        except ArgumentError:
            consulta_cursos = None
    return render_template("learning/curso_lista.html", consulta=consulta_cursos)


@instructor_profile.route("/instructor/group/list", methods=["GET"])
@login_required
@perfil_requerido("instructor")
@cache.cached(timeout=60, key_prefix=cache_key_with_auth_state)  # type: ignore[arg-type]
def lista_grupos() -> str:
    """Formulario para crear un nuevo grupo."""
    grupos = database.paginate(
        database.select(UsuarioGrupo),
        page=request.args.get("page", default=1, type=int),
        max_per_page=MAXIMO_RESULTADOS_EN_CONSULTA_PAGINADA,
        count=True,
    )

    _usuarios = database.session.execute(database.select(UsuarioGrupo))

    return render_template("admin/grupos/lista.html", grupos=grupos, usuarios=_usuarios)


@instructor_profile.route("/group/<ulid>", methods=["GET"])
@login_required
@perfil_requerido("instructor")
def grupo(ulid: str) -> str | Response:
    """Grupo de usuarios."""
    id_ = request.args.get("id", type=str)
    grupo_ = database.session.get(UsuarioGrupo, ulid)
    CONSULTA = database.paginate(
        database.select(Usuario)
        .options(load_only(Usuario.usuario, Usuario.nombre, Usuario.apellido, Usuario.tipo, Usuario.activo, Usuario.creado))
        .join(UsuarioGrupoMiembro)
        .filter(UsuarioGrupoMiembro.grupo == id_),
        page=request.args.get("page", default=1, type=int),
        max_per_page=MAXIMO_RESULTADOS_EN_CONSULTA_PAGINADA,
        count=True,
    )
    estudiantes = database.session.execute(
        select(Usuario.usuario, Usuario.nombre, Usuario.apellido).filter(Usuario.tipo == "student")
    ).all()
    tutores = database.session.execute(
        select(Usuario.usuario, Usuario.nombre, Usuario.apellido).filter(Usuario.tipo == "instructor")
    ).all()
    return render_template(
        "admin/grupos/grupo.html", consulta=CONSULTA, grupo=grupo_, tutores=tutores, estudiantes=estudiantes
    )


@instructor_profile.route(
    "/group/remove/<group>/<user>",
    methods=["GET"],
)
@login_required
@perfil_requerido("instructor")
def elimina_usuario__grupo(group: str, user: str) -> Response:
    """Elimina usuario de grupo."""
    database.session.execute(
        delete(UsuarioGrupoMiembro).where((UsuarioGrupoMiembro.usuario == user) & (UsuarioGrupoMiembro.grupo == group))
    )
    database.session.commit()
    return redirect(url_for("instructor_profile.grupo", ulid=group))


@instructor_profile.route(
    "/group/add",
    methods=[
        "POST",
    ],
)
@login_required
@perfil_requerido("instructor")
def agrega_usuario_a_grupo() -> Response:
    """Agrega un usuario a un grupo y redirecciona a la pagina del grupo."""
    id_ = request.form.get("id", type=str)
    registro = UsuarioGrupoMiembro(
        grupo=id_, usuario=request.form["usuario"], creado_por=current_user.usuario, creado=datetime.now()
    )
    database.session.add(registro)
    url_grupo = url_for("instructor_profile.grupo", ulid=id_)
    try:
        database.session.commit()
        flash(_("Usuario Agregado Correctamente."), "success")
        return redirect(url_grupo)
    except OperationalError:
        flash(_("No se pudo agregar al usuario."), "warning")
        return redirect(url_grupo)


# ---------------------------------------------------------------------------------------
# Evaluation Management Routes
# ---------------------------------------------------------------------------------------


@instructor_profile.route("/instructor/courses/<course_code>/evaluations", methods=["GET"])
@login_required
@perfil_requerido("instructor")
def course_evaluations(course_code: str) -> str | Response:
    """List evaluations for a course."""
    # Check if instructor has access to this course
    if current_user.tipo != "admin":
        instructor_assignment = (
            database.session.execute(
                select(DocenteCurso).filter_by(curso=course_code, usuario=current_user.usuario, vigente=True)
            )
            .scalars()
            .first()
        )
        if not instructor_assignment:
            flash(_("No tiene permisos para acceder a este curso."), "danger")
            return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_CURSOS))

    curso = database.session.execute(select(Curso).filter_by(codigo=course_code)).scalars().first()
    if not curso:
        flash(_("Curso no encontrado."), "danger")
        return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_CURSOS))

    # Get course sections and their evaluations
    secciones = (
        database.session.execute(select(CursoSeccion).filter_by(curso=course_code).order_by(CursoSeccion.indice))
        .scalars()
        .all()
    )
    evaluaciones = (
        database.session.execute(select(Evaluation).join(CursoSeccion).filter(CursoSeccion.curso == course_code))
        .scalars()
        .all()
    )

    return render_template("instructor/course_evaluations.html", curso=curso, secciones=secciones, evaluaciones=evaluaciones)


@instructor_profile.route("/instructor/courses/<course_code>/sections/<section_id>/evaluations/new", methods=["GET", "POST"])
@login_required
@perfil_requerido("instructor")
def new_evaluation(course_code: str, section_id: str) -> str | Response:
    """Create a new evaluation for a course section."""
    # Check permissions
    if current_user.tipo != "admin":
        instructor_assignment = (
            database.session.execute(
                select(DocenteCurso).filter_by(curso=course_code, usuario=current_user.usuario, vigente=True)
            )
            .scalars()
            .first()
        )
        if not instructor_assignment:
            flash(_("No tiene permisos para acceder a este curso."), "danger")
            return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_CURSOS))

    seccion = database.session.get(CursoSeccion, section_id)
    if not seccion or seccion.curso != course_code:
        flash(_("Sección no encontrada."), "danger")
        return redirect(url_for("instructor_profile.course_evaluations", course_code=course_code))

    form = EvaluationForm()

    if form.validate_on_submit():
        evaluacion = Evaluation(
            section_id=section_id,
            title=form.title.data,
            description=form.description.data,
            is_exam=form.is_exam.data,
            passing_score=float(form.passing_score.data),
            max_attempts=form.max_attempts.data,
            available_until=form.available_until.data,
            creado_por=current_user.usuario,
        )

        try:
            database.session.add(evaluacion)
            database.session.flush()
            update_evaluation_events(evaluacion.id)
            database.session.commit()
            flash(_("Evaluación creada correctamente."), "success")
            return redirect(url_for(ROUTE_INSTRUCTOR_EDIT_EVALUATION, course_code=course_code, evaluation_id=evaluacion.id))
        except OperationalError:
            database.session.rollback()
            flash(_("Error al crear la evaluación."), "danger")
            return redirect(url_for("instructor_profile.course_evaluations", course_code=course_code))

    return render_template("instructor/new_evaluation.html", form=form, seccion=seccion)


@instructor_profile.route("/instructor/evaluations", methods=["GET"])
@login_required
@perfil_requerido("instructor")
def evaluaciones_lista() -> str:
    """Lista todas las evaluaciones creadas por el instructor."""
    query = select(Evaluation).options(joinedload(Evaluation.section).joinedload(CursoSeccion.rel_curso))  # type: ignore[arg-type]
    if current_user.tipo == "admin":
        # Admin can see all evaluations
        evaluaciones = database.session.execute(query).unique().scalars().all()
    else:
        # Filter evaluations created by current instructor
        evaluaciones = (
            database.session.execute(query.filter_by(creado_por=current_user.usuario)).unique().scalars().all()
        )

    evaluation_ids = [evaluacion.id for evaluacion in evaluaciones]
    question_counts: dict[str, int] = {}
    pending: dict[str, int] = {}
    if evaluation_ids:
        question_counts = dict(
            iter(
                database.session.execute(
                    select(Question.evaluation_id, func.count(Question.id))
                    .where(Question.evaluation_id.in_(evaluation_ids))
                    .group_by(Question.evaluation_id)
                ).tuples()
            )
        )
        pending_counts = database.session.execute(
            select(EvaluationReopenRequest.evaluation_id, func.count(EvaluationReopenRequest.id))
            .filter_by(status="pending")
            .filter(EvaluationReopenRequest.evaluation_id.in_(evaluation_ids))
            .group_by(EvaluationReopenRequest.evaluation_id)
        )
        pending = dict(iter(pending_counts.tuples()))

    # Get course information for each evaluation from the eager-loaded joins
    evaluaciones_con_curso = []
    for evaluacion in evaluaciones:
        seccion = evaluacion.section
        curso = seccion.rel_curso if seccion else None
        evaluaciones_con_curso.append(
            {
                "evaluacion": evaluacion,
                "seccion": seccion,
                "curso": curso,
                "question_count": question_counts.get(evaluacion.id, 0),
            }
        )

    return render_template(
        "instructor/evaluaciones_lista.html", evaluaciones=evaluaciones_con_curso,
        pending=pending, now=datetime.now(), toggle_form=FlaskForm()
    )


@instructor_profile.route("/instructor/new-evaluation", methods=["GET"])
@login_required
@perfil_requerido("instructor")
def nueva_evaluacion_global() -> str:
    """Página para seleccionar curso y sección antes de crear una evaluación."""
    if current_user.tipo == "admin":
        cursos_list = database.session.execute(select(Curso)).scalars().all()
    else:
        # Get courses assigned to this instructor
        cursos_list = (
            database.session.execute(
                select(Curso).join(DocenteCurso).filter(DocenteCurso.usuario == current_user.usuario, DocenteCurso.vigente)
            )  # noqa: E712
            .scalars()
            .all()
        )

    return render_template("instructor/nueva_evaluacion_global.html", cursos=cursos_list)


@instructor_profile.route("/instructor/evaluations/<evaluation_id>/edit", methods=["GET", "POST"])
@login_required
@perfil_requerido("instructor")
def edit_evaluation(evaluation_id: str) -> str | Response:
    """Editar una evaluación existente."""
    evaluacion = database.session.get(Evaluation, evaluation_id)
    if not evaluacion:
        flash(MESSAGE_EVALUACION_NO_ENCONTRADA, "danger")
        return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_EVALUACIONES_LISTA))

    # Check permissions
    if current_user.tipo != "admin" and evaluacion.creado_por != current_user.usuario:
        flash(_("No tiene permisos para editar esta evaluación."), "danger")
        return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_EVALUACIONES_LISTA))

    seccion = database.session.get(CursoSeccion, evaluacion.section_id)
    curso = database.session.execute(select(Curso).filter_by(codigo=seccion.curso)).scalars().first() if seccion else None

    form = EvaluationForm(obj=evaluacion)

    if form.validate_on_submit():
        evaluacion.title = form.title.data
        evaluacion.description = form.description.data
        evaluacion.is_exam = form.is_exam.data
        evaluacion.passing_score = float(form.passing_score.data)
        evaluacion.max_attempts = form.max_attempts.data
        if "available_until" in request.form:
            evaluacion.available_until = form.available_until.data

        try:
            update_evaluation_events(evaluation_id)
            database.session.commit()
            flash(_("Evaluación actualizada correctamente."), "success")
            return redirect(url_for(ROUTE_INSTRUCTOR_EDIT_EVALUATION, evaluation_id=evaluation_id))
        except OperationalError:
            database.session.rollback()
            flash(_("Error al actualizar la evaluación."), "danger")

    # Get questions for this evaluation
    preguntas = (
        database.session.execute(select(Question).filter_by(evaluation_id=evaluation_id).order_by(Question.order))
        .scalars()
        .all()
    )

    course_code = curso.codigo if curso else ""

    return render_template(
        "instructor/edit_evaluation.html",
        form=form,
        evaluacion=evaluacion,
        preguntas=preguntas,
        course_code=course_code,
    )


@instructor_profile.route("/instructor/evaluations/<evaluation_id>/toggle", methods=["POST"])
@login_required
@perfil_requerido("instructor")
def toggle_evaluation_status(evaluation_id: str) -> Response:
    """Habilitar o deshabilitar una evaluación."""
    evaluacion = database.session.get(Evaluation, evaluation_id)
    if not evaluacion:
        flash(MESSAGE_EVALUACION_NO_ENCONTRADA, "danger")
        return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_EVALUACIONES_LISTA))

    # Check permissions
    if current_user.tipo != "admin" and evaluacion.creado_por != current_user.usuario:
        flash(_("No tiene permisos para modificar esta evaluación."), "danger")
        return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_EVALUACIONES_LISTA))

    if not FlaskForm().validate_on_submit():
        abort(400)
    evaluacion.enabled = not evaluacion.enabled
    try:
        update_evaluation_events(evaluation_id)
        database.session.commit()
        flash(_("Evaluación habilitada.") if evaluacion.enabled else _("Evaluación deshabilitada."), "success")
    except OperationalError:
        database.session.rollback()
        flash(_("Error al cambiar el estado de la evaluación."), "danger")

    return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_EVALUACIONES_LISTA))


@instructor_profile.route("/instructor/evaluations/<evaluation_id>/questions/new", methods=["GET", "POST"])
@login_required
@perfil_requerido("instructor")
def new_question(evaluation_id: str) -> str | Response:
    """Crear una nueva pregunta para una evaluación."""
    evaluacion = database.session.get(Evaluation, evaluation_id)
    if not evaluacion:
        flash(MESSAGE_EVALUACION_NO_ENCONTRADA, "danger")
        return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_EVALUACIONES_LISTA))

    # Check permissions
    if current_user.tipo != "admin" and evaluacion.creado_por != current_user.usuario:
        flash(_("No tiene permisos para editar esta evaluación."), "danger")
        return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_EVALUACIONES_LISTA))

    form = QuestionForm()

    if form.validate_on_submit():
        # Get the next order number for this evaluation
        max_order = database.session.execute(
            select(database.func.max(Question.order)).filter_by(evaluation_id=evaluation_id)
        ).scalar()
        next_order = (max_order or 0) + 1

        question = Question(
            evaluation_id=evaluation_id,
            type=form.type.data,
            text=form.text.data,
            explanation=form.explanation.data,
            order=next_order,
            creado_por=current_user.usuario,
        )

        try:
            database.session.add(question)
            database.session.flush()  # Get the question ID

            # Create default options based on question type
            if form.type.data == "boolean":
                # Create True/False options for boolean questions
                true_option = QuestionOption(
                    question_id=question.id,
                    text=_("Verdadero"),
                    is_correct=False,  # Default to false, user needs to set correct answer
                    creado_por=current_user.usuario,
                )
                false_option = QuestionOption(
                    question_id=question.id,
                    text=_("Falso"),
                    is_correct=False,
                    creado_por=current_user.usuario,
                )
                database.session.add(true_option)
                database.session.add(false_option)
            else:
                # Create default options for multiple choice questions
                for i in range(4):  # Create 4 default options
                    option = QuestionOption(
                        question_id=question.id,
                        text=_("Opción %(num)s", num=i + 1),
                        is_correct=False,
                        creado_por=current_user.usuario,
                    )
                    database.session.add(option)

            database.session.commit()
            flash(_("Pregunta creada correctamente."), "success")
            return redirect(url_for(ROUTE_INSTRUCTOR_EDIT_EVALUATION, evaluation_id=evaluation_id))
        except OperationalError:
            flash(_("Error al crear la pregunta."), "danger")

    return render_template("instructor/new_question.html", form=form, evaluacion=evaluacion)


@instructor_profile.route("/instructor/questions/<question_id>/edit", methods=["GET", "POST"])
@login_required
@perfil_requerido("instructor")
def edit_question(question_id: str) -> str | Response:
    """Edit an existing question."""
    question = database.session.get(Question, question_id)
    if not question:
        flash(MESSAGE_PREGUNTA_NO_ENCONTRADA, "danger")
        return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_EVALUACIONES_LISTA))

    # Get the evaluation to check permissions
    evaluacion = database.session.get(Evaluation, question.evaluation_id)
    if not evaluacion:
        flash(MESSAGE_EVALUACION_NO_ENCONTRADA, "danger")
        return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_EVALUACIONES_LISTA))

    # Check permissions
    if current_user.tipo != "admin" and evaluacion.creado_por != current_user.usuario:
        flash(_("No tiene permisos para editar esta pregunta."), "danger")
        return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_EVALUACIONES_LISTA))

    form = QuestionForm(obj=question)

    if form.validate_on_submit():
        try:
            question.text = form.text.data
            question.type = form.type.data
            question.explanation = form.explanation.data

            database.session.commit()
            flash(_("Pregunta actualizada correctamente."), "success")
            return redirect(url_for(ROUTE_INSTRUCTOR_EDIT_EVALUATION, evaluation_id=question.evaluation_id))
        except OperationalError:
            flash(_("Error al actualizar la pregunta."), "danger")

    return render_template("instructor/edit_question.html", form=form, question=question, evaluacion=evaluacion)


@instructor_profile.route("/instructor/reopen/<request_id>", methods=["POST"])
@login_required
@perfil_requerido("instructor")
def review_reopen(request_id: str) -> Response:
    """Resolve a pending request once, without changing the class-wide attempt limit."""
    decision = request.form.get("decision")
    if decision not in {"approved", "rejected"} or not FlaskForm().validate_on_submit():
        abort(400)
    item = database.session.get(EvaluationReopenRequest, request_id, with_for_update=True)
    if not item:
        abort(404)
    if current_user.tipo != "admin" and item.evaluation.creado_por != current_user.usuario:
        abort(403)
    evaluation_id = item.evaluation_id
    if item.status == "pending":
        item.status = decision
        item.reviewed_at = datetime.now()
        item.approved_by = current_user.usuario
        database.session.commit()
        flash(_("Se concedió un intento adicional.") if decision == "approved" else _("Solicitud rechazada."), "success")
    else:
        flash(_("Esta solicitud ya fue revisada."), "info")
    return redirect(url_for("instructor_profile.evaluation_results", evaluation_id=evaluation_id))


@instructor_profile.route("/instructor/evaluations/<evaluation_id>/results", methods=["GET"])
@login_required
@perfil_requerido("instructor")
def evaluation_results(evaluation_id: str) -> str | Response:
    """View results and statistics for an evaluation."""
    evaluacion = database.session.get(Evaluation, evaluation_id)
    if not evaluacion:
        flash(MESSAGE_EVALUACION_NO_ENCONTRADA, "danger")
        return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_EVALUACIONES_LISTA))

    # Check permissions
    if current_user.tipo != "admin" and evaluacion.creado_por != current_user.usuario:
        flash(_("No tiene permisos para ver los resultados de esta evaluación."), "danger")
        return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_EVALUACIONES_LISTA))

    # Aggregate statistics in SQL instead of loading every attempt into memory
    total_attempts, completed_count, passed_attempts, score_sum = database.session.execute(
        select(
            func.count(EvaluationAttempt.id),
            func.count(EvaluationAttempt.submitted_at),
            func.coalesce(func.sum(case((EvaluationAttempt.passed.is_(True), 1), else_=0)), 0),
            func.coalesce(
                func.sum(
                    case(
                        (
                            and_(
                                EvaluationAttempt.submitted_at.isnot(None),
                                EvaluationAttempt.score.isnot(None),
                                EvaluationAttempt.score != 0,
                            ),
                            EvaluationAttempt.score,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
        ).filter_by(evaluation_id=evaluation_id)
    ).one()
    total_attempts = int(total_attempts or 0)
    completed_count = int(completed_count or 0)
    passed_attempts = int(passed_attempts or 0)

    # Only the 10 most recent completed attempts are needed for the table
    attempts = database.session.execute(
        select(
            EvaluationAttempt.user_id,
            EvaluationAttempt.score,
            EvaluationAttempt.passed,
            EvaluationAttempt.submitted_at,
            EvaluationAttempt.was_late,
        )
        .where(EvaluationAttempt.evaluation_id == evaluation_id, EvaluationAttempt.submitted_at.isnot(None))
        .order_by(EvaluationAttempt.submitted_at.desc(), EvaluationAttempt.id.desc())
        .limit(10)
    ).all()

    # Get course information
    seccion = database.session.get(CursoSeccion, evaluacion.section_id)
    curso = database.session.execute(select(Curso).filter_by(codigo=seccion.curso)).scalars().first() if seccion else None

    statistics = {
        "total_attempts": total_attempts,
        "completed_attempts": completed_count,
        "passed_attempts": passed_attempts,
        "pass_rate": (passed_attempts / completed_count * 100) if completed_count else 0,
        "average_score": (score_sum / completed_count) if completed_count else 0,
    }

    return render_template(
        "instructor/evaluation_results.html",
        evaluacion=evaluacion,
        curso=curso,
        seccion=seccion,
        attempts=attempts,
        statistics=statistics,
        now=datetime.now(),
        review_form=FlaskForm(),
        pending_requests=database.session.scalars(
            select(EvaluationReopenRequest).filter_by(evaluation_id=evaluation_id, status="pending")
            .order_by(EvaluationReopenRequest.timestamp)
        ).all(),
    )


@instructor_profile.route("/instructor/questions/<question_id>/options/new", methods=["GET", "POST"])
@login_required
@perfil_requerido("instructor")
def new_question_option(question_id: str) -> str | Response:
    """Add a new option to a question."""
    question = database.session.get(Question, question_id)
    if not question:
        flash(MESSAGE_PREGUNTA_NO_ENCONTRADA, "danger")
        return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_EVALUACIONES_LISTA))

    # Get the evaluation to check permissions
    evaluacion = database.session.get(Evaluation, question.evaluation_id)
    if not evaluacion:
        flash(MESSAGE_EVALUACION_NO_ENCONTRADA, "danger")
        return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_EVALUACIONES_LISTA))

    # Check permissions
    if current_user.tipo != "admin" and evaluacion.creado_por != current_user.usuario:
        flash(_("No tiene permisos para editar esta pregunta."), "danger")
        return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_EVALUACIONES_LISTA))

    # For boolean questions, limit to 2 options
    if question.type == "boolean":
        existing_options = database.session.execute(select(QuestionOption).filter_by(question_id=question_id)).scalars().all()
        if len(existing_options) >= 2:
            flash(_("Las preguntas de verdadero/falso solo pueden tener 2 opciones."), "warning")
            return redirect(url_for(ROUTE_INSTRUCTOR_EDIT_EVALUATION, evaluation_id=question.evaluation_id))

    from now_lms.forms import QuestionOptionForm

    form = QuestionOptionForm()

    if form.validate_on_submit():
        option = QuestionOption(
            question_id=question_id,
            text=form.text.data,
            is_correct=form.is_correct.data,
            creado_por=current_user.usuario,
        )

        try:
            database.session.add(option)
            database.session.commit()
            flash(_("Opción agregada correctamente."), "success")
            return redirect(url_for(ROUTE_INSTRUCTOR_EDIT_EVALUATION, evaluation_id=question.evaluation_id))
        except OperationalError:
            flash(_("Error al agregar la opción."), "danger")

    return render_template("instructor/new_question_option.html", form=form, question=question, evaluacion=evaluacion)


@instructor_profile.route("/instructor/options/<option_id>/edit", methods=["GET", "POST"])
@login_required
@perfil_requerido("instructor")
def edit_question_option(option_id: str) -> str | Response:
    """Edit an existing question option."""
    option = database.session.get(QuestionOption, option_id)
    if not option:
        flash(_("Opción no encontrada."), "danger")
        return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_EVALUACIONES_LISTA))

    question = database.session.get(Question, option.question_id)
    if not question:
        flash(MESSAGE_PREGUNTA_NO_ENCONTRADA, "danger")
        return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_EVALUACIONES_LISTA))

    # Get the evaluation to check permissions
    evaluacion = database.session.get(Evaluation, question.evaluation_id)
    if not evaluacion:
        flash(MESSAGE_EVALUACION_NO_ENCONTRADA, "danger")
        return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_EVALUACIONES_LISTA))

    # Check permissions
    if current_user.tipo != "admin" and evaluacion.creado_por != current_user.usuario:
        flash(_("No tiene permisos para editar esta opción."), "danger")
        return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_EVALUACIONES_LISTA))

    from now_lms.forms import QuestionOptionForm

    form = QuestionOptionForm(obj=option)

    if form.validate_on_submit():
        try:
            option.text = form.text.data
            option.is_correct = form.is_correct.data
            option.modificado_por = current_user.usuario

            database.session.commit()
            flash(_("Opción actualizada correctamente."), "success")
            return redirect(url_for(ROUTE_INSTRUCTOR_EDIT_EVALUATION, evaluation_id=question.evaluation_id))
        except OperationalError:
            flash(_("Error al actualizar la opción."), "danger")

    return render_template(
        "instructor/edit_question_option.html", form=form, option=option, question=question, evaluacion=evaluacion
    )


@instructor_profile.route("/instructor/options/<option_id>/delete", methods=["POST"])
@login_required
@perfil_requerido("instructor")
def delete_question_option(option_id: str) -> Response:
    """Delete a question option."""
    option = database.session.get(QuestionOption, option_id)
    if not option:
        flash(_("Opción no encontrada."), "danger")
        return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_EVALUACIONES_LISTA))

    question = database.session.get(Question, option.question_id)
    if not question:
        flash(MESSAGE_PREGUNTA_NO_ENCONTRADA, "danger")
        return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_EVALUACIONES_LISTA))

    # Get the evaluation to check permissions
    evaluacion = database.session.get(Evaluation, question.evaluation_id)
    if not evaluacion:
        flash(MESSAGE_EVALUACION_NO_ENCONTRADA, "danger")
        return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_EVALUACIONES_LISTA))

    # Check permissions
    if current_user.tipo != "admin" and evaluacion.creado_por != current_user.usuario:
        flash(_("No tiene permisos para eliminar esta opción."), "danger")
        return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_EVALUACIONES_LISTA))

    # Check if this would leave the question with too few options
    remaining_options = database.session.execute(
        select(database.func.count(QuestionOption.id)).filter_by(question_id=question.id)
    ).scalar()

    if remaining_options is not None and remaining_options <= 2:
        flash(_("No se puede eliminar esta opción. Las preguntas necesitan al menos 2 opciones."), "warning")
        return redirect(url_for(ROUTE_INSTRUCTOR_EDIT_EVALUATION, evaluation_id=question.evaluation_id))

    try:
        database.session.delete(option)
        database.session.commit()
        flash(_("Opción eliminada correctamente."), "success")
    except OperationalError:
        flash(_("Error al eliminar la opción."), "danger")

    return redirect(url_for(ROUTE_INSTRUCTOR_EDIT_EVALUATION, evaluation_id=question.evaluation_id))


@instructor_profile.route("/instructor/questions/<question_id>/delete", methods=["POST"])
@login_required
@perfil_requerido("instructor")
def delete_question(question_id: str) -> Response:
    """Delete a question and all its options."""
    question = database.session.get(Question, question_id)
    if not question:
        flash(MESSAGE_PREGUNTA_NO_ENCONTRADA, "danger")
        return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_EVALUACIONES_LISTA))

    # Get the evaluation to check permissions
    evaluacion = database.session.get(Evaluation, question.evaluation_id)
    if not evaluacion:
        flash(MESSAGE_EVALUACION_NO_ENCONTRADA, "danger")
        return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_EVALUACIONES_LISTA))

    # Check permissions
    if current_user.tipo != "admin" and evaluacion.creado_por != current_user.usuario:
        flash(_("No tiene permisos para eliminar esta pregunta."), "danger")
        return redirect(url_for(ROUTE_INSTRUCTOR_PROFILE_EVALUACIONES_LISTA))

    try:
        # Delete the question (options will be deleted automatically due to cascade)
        database.session.delete(question)
        database.session.commit()
        flash(_("Pregunta eliminada correctamente."), "success")
    except OperationalError:
        flash(_("Error al eliminar la pregunta."), "danger")

    return redirect(url_for(ROUTE_INSTRUCTOR_EDIT_EVALUATION, evaluation_id=question.evaluation_id))
