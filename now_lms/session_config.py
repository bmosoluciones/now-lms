# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2025 - 2026 BMO Soluciones, S.A.
"""Session configuration for multi-worker/multi-threaded environments.

This module configures Flask sessions to work properly with production WSGI
servers (Gunicorn, Waitress) that use multiple workers or threads. It supports:
- Redis (preferred): Shared session storage across workers/threads
- SQLAlchemy: Database-backed session storage as fallback when Redis is unavailable
- NullSession: For testing environments

When running with production WSGI servers (multiple workers or threads), the
default Flask session (cookie-based) can cause erratic behavior because each
worker/thread may have its own memory space. This module ensures sessions are
properly shared.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------------------
# Standard library
# ---------------------------------------------------------------------------------------
import os

# ---------------------------------------------------------------------------------------
# Third-party libraries
# ---------------------------------------------------------------------------------------
from flask import Flask

# ---------------------------------------------------------------------------------------
# Local resources
# ---------------------------------------------------------------------------------------
from now_lms.logs import log

# Global variable to track if we've created the session model
_session_model_created = False


def get_session_config(app: Flask | None = None) -> dict[str, object] | None:
    """
    Determine the best session storage backend available.

    Priority order:
    1. Redis (if REDIS_URL or SESSION_REDIS_URL is set)
    2. SQLAlchemy (database-backed session storage)
    3. None (for testing - use default Flask sessions)

    Returns:
        dict: Configuration dictionary for Flask-Session, or None to skip
    """
    # Use the application configuration rather than the import-time TESTING
    # constant.  Application factories can create production and test apps in
    # the same interpreter, and session selection must follow the app being
    # initialized.
    if app is not None and app.config.get("TESTING"):
        # In testing mode, don't use Flask-Session at all
        # Flask's default signed cookie sessions work fine for tests
        return None

    # Use the Redis URL check pattern from now_lms/cache.py line 45
    redis_url = os.environ.get("SESSION_REDIS_URL") or os.environ.get("CACHE_REDIS_URL") or os.environ.get("REDIS_URL")

    if redis_url:
        log.info("Configuring Redis-based session storage for multi-worker/multi-threaded WSGI servers")

        # Import Redis client
        try:
            import redis

            redis_client = redis.from_url(redis_url)
        except ImportError:
            log.error("Redis library not installed. Install with: pip install redis")
            raise

        return {
            "SESSION_TYPE": "redis",
            "SESSION_REDIS": redis_client,  # Must be Redis client object, not URL string
            "SESSION_PERMANENT": False,
            "SESSION_USE_SIGNER": True,  # Ensures sessions cannot be modified
            "SESSION_KEY_PREFIX": "session:",
            "PERMANENT_SESSION_LIFETIME": 86400,  # 24 hours
            "SESSION_COOKIE_HTTPONLY": True,
            "SESSION_COOKIE_SECURE": os.environ.get("FLASK_ENV") == "production",
            "SESSION_COOKIE_SAMESITE": "Lax",
        }

    # Fallback to SQLAlchemy-backed session storage
    # This uses the database to store sessions, which works across WSGI workers/threads
    log.info("Configuring SQLAlchemy-based session storage for multi-worker/multi-threaded WSGI servers")

    return {
        "SESSION_TYPE": "sqlalchemy",
        "SESSION_SQLALCHEMY": None,  # Will be set in init_session with the app's db instance
        "SESSION_SQLALCHEMY_TABLE": "flask_sessions",
        "SESSION_PERMANENT": False,
        "SESSION_USE_SIGNER": True,  # Ensures sessions cannot be modified
        "PERMANENT_SESSION_LIFETIME": 86400,  # 24 hours
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SECURE": os.environ.get("FLASK_ENV") == "production",
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_CLEANUP_N_REQUESTS": 100,  # Cleanup expired sessions every 100 requests on average
    }


def _warn_secret_key(secret_key) -> None:
    """Warn when the application secret is missing or weak."""
    if not secret_key or secret_key in {"dev", "development", "test"}:
        log.warning(
            "SECRET_KEY is not set or using default value! "
            "Set a unique SECRET_KEY for production: export SECRET_KEY=$(openssl rand -hex 32)"
        )
    elif len(str(secret_key)) < 32:
        log.warning(f"SECRET_KEY is too short ({len(str(secret_key))} chars). Use at least 32 characters for better security.")


def _prepare_session_config(session_config: dict) -> dict:
    """Add application-specific dependencies to session configuration."""
    if session_config.get("SESSION_TYPE") == "sqlalchemy":
        from now_lms.db import database

        session_config["SESSION_SQLALCHEMY"] = database
        if _session_model_created:
            log.debug("Session model already created, reusing existing model")
    return session_config


def _initialize_session_backend(app: Flask, session_config: dict) -> None:
    """Install and verify the Flask-Session backend."""
    from flask_session import Session
    from flask_session.base import ServerSideSessionInterface

    app.config.update(session_config)
    Session(app)
    if not isinstance(app.session_interface, ServerSideSessionInterface):
        raise RuntimeError(f"Flask-Session did not install a server-side interface for {session_config.get('SESSION_TYPE')}")


def _log_session_backend(session_config: dict) -> None:
    """Log backend diagnostics and multi-worker recommendations."""
    session_type = session_config.get("SESSION_TYPE", "unknown")
    log.info(f"Session storage initialized: {session_type}")
    workers_env = os.environ.get("NOW_LMS_WORKERS") or os.environ.get("WORKERS")
    num_workers = int(workers_env) if workers_env else 1
    if session_type == "redis":
        log.info("Using Redis for session storage - optimal for multi-worker WSGI servers")
        redis_client = session_config.get("SESSION_REDIS")
        if redis_client:
            try:
                redis_client.ping()
                log.info("Redis connection verified successfully")
            except Exception as exc:
                raise RuntimeError("Configured Redis session backend is unavailable") from exc
    elif session_type == "sqlalchemy":
        log.info("Using SQLAlchemy database for session storage - works with multi-worker/multi-threaded WSGI servers")
        log.info(f"Session table: {session_config.get('SESSION_SQLALCHEMY_TABLE', 'flask_sessions')}")
        if num_workers > 1:
            log.warning(
                f"Running with {num_workers} workers using database backend. Redis is recommended for better performance."
            )
    else:
        log.warning(f"Unknown session type: {session_type}")
        if num_workers > 1:
            log.warning("Running with multiple workers without shared session storage; sessions may not persist correctly.")


def init_session(app: Flask) -> None:
    """
    Initialize Flask-Session with the appropriate backend.

    This function must be called after the Flask app is configured
    but before request handling begins.

    Args:
        app: Flask application instance

    Note:
        This ensures sessions work correctly with production WSGI servers
        (Gunicorn, Waitress) using multi-worker/multi-threaded architectures
        by using shared storage (Redis or database) instead of in-memory sessions.
    """
    global _session_model_created

    # Check if session is already initialized for this app
    if hasattr(app, "_session_initialized"):
        log.debug("Session already initialized for this app, skipping")
        return

    try:
        _warn_secret_key(app.config.get("SECRET_KEY"))

        # Get the session configuration
        session_config = get_session_config(app)

        # If None (testing mode), skip Flask-Session initialization
        if session_config is None:
            log.debug("Skipping Flask-Session initialization for testing mode")
            app._session_initialized = True
            return

        session_config = _prepare_session_config(session_config)
        _initialize_session_backend(app, session_config)
        if session_config.get("SESSION_TYPE") == "sqlalchemy":
            _session_model_created = True

        # Mark as initialized
        app._session_initialized = True

        _log_session_backend(session_config)

    except ImportError:
        log.error(
            "Flask-Session is not installed. Sessions may not work correctly "
            "with multi-worker/multi-threaded WSGI servers. Install with: pip install flask-session"
        )
        raise
    except Exception as e:
        log.error(f"Failed to initialize session storage: {e}")
        raise


def _ensure_sqlalchemy_session_storage(app: Flask) -> None:
    """Ensure the SQLAlchemy session table exists."""
    from now_lms.db import database
    from sqlalchemy import inspect

    table_name = app.config.get("SESSION_SQLALCHEMY_TABLE", "flask_sessions")
    with app.app_context():
        if table_name not in inspect(database.engine).get_table_names():
            log.warning(f"Session table '{table_name}' missing — creating it now")
            app.__dict__.pop("_session_initialized", None)
            init_session(app)
        if table_name not in inspect(database.engine).get_table_names():
            raise RuntimeError(f"Failed to create session table '{table_name}'. Check database permissions and configuration.")
    log.info(f"Session table '{table_name}' verified — sqlalchemy backend ready")


def _ensure_redis_session_storage(app: Flask) -> None:
    """Verify a configured Redis session backend."""
    redis_client = app.config.get("SESSION_REDIS")
    if redis_client is None:
        return
    try:
        redis_client.ping()
        log.info("Redis session backend verified")
    except Exception as exc:
        raise RuntimeError("Redis session backend is unavailable") from exc


def ensure_session_storage(app: Flask) -> None:
    """Ensure session storage is initialized and the session table exists.

    This function must be called BEFORE the WSGI server starts accepting
    requests.  It guarantees that:
    1. ``init_session`` has been called (Flask-Session is active).
    2. The ``flask_sessions`` table (or equivalent) exists in the database.

    Args:
        app: Flask application instance

    Raises:
        RuntimeError: If the session backend cannot be initialized.
    """
    # 1. Initialize session if not already done
    if not hasattr(app, "_session_initialized"):
        log.info("Session not yet initialized — calling init_session now")
        init_session(app)

    session_type = app.config.get("SESSION_TYPE")

    if session_type == "sqlalchemy":
        _ensure_sqlalchemy_session_storage(app)
    elif session_type == "redis":
        _ensure_redis_session_storage(app)
    else:
        log.warning(f"Session type '{session_type}' — sessions may not persist across threads")


def prepare_preloaded_app(_server) -> None:
    """Share the preloaded object graph without each child dirtying its GC metadata."""
    import gc

    from sqlalchemy.orm import configure_mappers

    configure_mappers()
    gc.collect()
    gc.freeze()


def reset_connections_after_fork(_server, _worker) -> None:
    """Discard connection pools inherited by a newly forked Gunicorn worker."""
    # lms_app is already constructed before the embedded Gunicorn application
    # starts, even when preload_app is false. SQLAlchemy explicitly recommends
    # disposing inherited pools in the child process.
    from now_lms import lms_app
    from now_lms.db import database

    with lms_app.app_context():
        for engine in database.engines.values():
            engine.dispose(close=False)

    redis_client = lms_app.config.get("SESSION_REDIS")
    if redis_client is not None:
        redis_client.connection_pool.reset()

    log.info(f"Reset inherited session/database connections in Gunicorn worker {_worker.pid}")
