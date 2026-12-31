# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2025 - 2026 BMO Soluciones, S.A.

"""
NOW Learning Management System.

Evaluation helper functions.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------------------
# Third-party libraries
# ---------------------------------------------------------------------------------------
from sqlalchemy import and_, func

# ---------------------------------------------------------------------------------------
# Local resources
# ---------------------------------------------------------------------------------------
from now_lms.db import CursoSeccion, EstudianteCurso, Evaluation, EvaluationAttempt, Pago, database
from now_lms.i18n import _


def check_user_evaluations_completed(course_code: str, user_id: str) -> tuple[bool, int, int]:
    """
    Check if a user has passed all evaluations for a course.

    Args:
        course_code (str): The course code
        user_id (str): The user ID

    Returns:
        tuple: (all_passed, failed_evaluations_count, total_evaluations_count)
    """
    # Get all evaluations for the course
    evaluations = (
        database.session.execute(database.select(Evaluation).join(CursoSeccion).filter(CursoSeccion.curso == course_code))
        .scalars()
        .all()
    )

    if not evaluations:
        # No evaluations = all passed
        return True, 0, 0

    total_evaluations = len(evaluations)
    failed_count = 0

    for evaluation in evaluations:
        # Check if user has passed this evaluation
        passed_attempt = (
            database.session.execute(
                database.select(EvaluationAttempt).filter(
                    and_(
                        EvaluationAttempt.evaluation_id == evaluation.id,
                        EvaluationAttempt.user_id == user_id,
                        EvaluationAttempt.passed,
                    )
                )
            )
            .scalars()
            .first()
        )

        if not passed_attempt:
            failed_count += 1

    all_passed = failed_count == 0
    return all_passed, failed_count, total_evaluations


def get_user_evaluation_status(course_code: str, user_id: str) -> dict[str, object]:
    """
    Get detailed evaluation status for a user in a course.

    Args:
        course_code (str): The course code
        user_id (str): The user ID

    Returns:
        dict: Evaluation status information
    """
    evaluations = (
        database.session.execute(database.select(Evaluation).join(CursoSeccion).filter(CursoSeccion.curso == course_code))
        .scalars()
        .all()
    )

    status: dict[str, object] = {
        "total_evaluations": len(evaluations),
        "passed_evaluations": 0,
        "failed_evaluations": 0,
        "pending_evaluations": 0,
        "evaluation_details": [],
    }

    for evaluation in evaluations:
        # Get user's best attempt for this evaluation
        best_attempt = (
            database.session.execute(
                database.select(EvaluationAttempt)
                .filter(and_(EvaluationAttempt.evaluation_id == evaluation.id, EvaluationAttempt.user_id == user_id))
                .order_by(EvaluationAttempt.score.desc())
            )
            .scalars()
            .first()
        )

        passed_evaluations = status["passed_evaluations"]
        failed_evaluations = status["failed_evaluations"]
        pending_evaluations = status["pending_evaluations"]
        evaluation_details = status["evaluation_details"]

        assert isinstance(passed_evaluations, int)
        assert isinstance(failed_evaluations, int)
        assert isinstance(pending_evaluations, int)
        assert isinstance(evaluation_details, list)

        if best_attempt:
            if best_attempt.passed:
                status["passed_evaluations"] = passed_evaluations + 1
                eval_status = "passed"
            else:
                status["failed_evaluations"] = failed_evaluations + 1
                eval_status = "failed"
        else:
            status["pending_evaluations"] = pending_evaluations + 1
            eval_status = "pending"

        evaluation_details.append(
            {
                "evaluation_id": evaluation.id,
                "title": evaluation.title,
                "is_exam": evaluation.is_exam,
                "passing_score": evaluation.passing_score,
                "status": eval_status,
                "best_score": best_attempt.score if best_attempt else None,
                "attempts_count": database.session.execute(
                    database.select(func.count(EvaluationAttempt.id)).filter(
                        and_(EvaluationAttempt.evaluation_id == evaluation.id, EvaluationAttempt.user_id == user_id)
                    )
                ).scalar(),
            }
        )
        status["evaluation_details"] = evaluation_details

    return status


def can_user_receive_certificate(course_code: str, user_id: str) -> tuple[bool, str]:
    """Check if a user can receive a certificate for a course.

    This includes checking both resource completion and evaluation completion.

    Args:
        course_code (str): The course code
        user_id (str): The user ID

    Returns:
        tuple: (can_receive, blocking_reason)
    """
    audit = database.session.scalar(
        database.select(Pago.audit).join(EstudianteCurso, EstudianteCurso.pago == Pago.id)
        .filter(EstudianteCurso.curso == course_code, EstudianteCurso.usuario == user_id)
    )
    if audit:
        return False, _("La inscripción como oyente no incluye certificado.")

    # Check evaluation completion
    all_evaluations_passed, failed_count, total_evaluations = check_user_evaluations_completed(course_code, user_id)

    if not all_evaluations_passed:
        return (
            False,
            _("Debe aprobar todas las evaluaciones. %(failed)d de %(total)d evaluaciones no aprobadas.")
            % {"failed": failed_count, "total": total_evaluations},
        )

    # Check resource completion (existing functionality)
    from now_lms.db import CursoUsuarioAvance

    avance = (
        database.session.execute(
            database.select(CursoUsuarioAvance).filter(
                and_(CursoUsuarioAvance.curso == course_code, CursoUsuarioAvance.usuario == user_id)
            )
        )
        .scalars()
        .first()
    )

    if not avance or not avance.completado:
        return False, _("Debe completar todos los recursos del curso.")

    return True, _("Cumple todos los requisitos para recibir el certificado.")
