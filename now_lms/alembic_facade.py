# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2025 - 2026 BMO Soluciones, S.A.
"""Lazy Flask-Alembic facade.

Flask-Alembic pulls in Alembic, Mako and Pygments at import time. Web routes never
use migrations, so importing them for every worker is pure startup and resident
memory cost. This facade keeps the ``now_lms.alembic`` API working while importing
and installing the real extension only when a migration or the ``flask db`` CLI is
actually used.
"""

from __future__ import annotations

from typing import Any
from weakref import WeakSet

import click
from flask import current_app, has_app_context


class _LazyAlembicCLI(click.Group):
    """Click ``db`` group that delegates subcommands to Flask-Alembic lazily."""

    def __init__(self, facade: LazyAlembic):
        super().__init__(name="db", callback=self._callback, help="Perform database migrations.")
        self._facade = facade

    def _callback(self, ctx: click.Context) -> None:
        self._facade._ensure_initialized_for_current_app()
        ctx.obj = current_app.extensions["alembic"]

    def list_commands(self, ctx: click.Context) -> list[str]:
        from flask_alembic.cli import cli as real_cli

        return real_cli.list_commands(ctx)

    def get_command(self, ctx: click.Context, cmd_name: str) -> click.Command | None:
        from flask_alembic.cli import cli as real_cli

        return real_cli.get_command(ctx, cmd_name)


class LazyAlembic:
    """Proxy around :class:`flask_alembic.Alembic` with deferred imports."""

    def __init__(self) -> None:
        self._extension: Any = None
        self._apps: WeakSet[Any] = WeakSet()
        self._initialized_apps: WeakSet[Any] = WeakSet()

    def _get_extension(self) -> Any:
        if self._extension is None:
            from flask_alembic import Alembic as RealAlembic

            self._extension = RealAlembic(command_name="")
        return self._extension

    def _ensure_initialized_for_current_app(self) -> Any:
        if has_app_context():
            app = current_app._get_current_object()
            if app in self._apps and app not in self._initialized_apps:
                extension = self._get_extension()
                extension.init_app(app)
                self._initialized_apps.add(app)
        return self._extension

    def init_app(self, app: Any) -> None:
        """Register an application without importing Flask-Alembic yet."""
        if app in self._apps:
            return

        self._apps.add(app)
        app.extensions["alembic"] = self
        config = app.config.setdefault("ALEMBIC", {})
        config.setdefault("path_separator", "os")
        config.setdefault("script_location", "migrations")
        config.setdefault("version_locations", [])
        context = app.config.setdefault("ALEMBIC_CONTEXT", {})
        context.setdefault("compare_server_default", True)
        app.cli.add_command(_LazyAlembicCLI(self), "db")

    def __getattr__(self, name: str) -> Any:
        extension = self._ensure_initialized_for_current_app()
        if extension is None:
            extension = self._get_extension()
        return getattr(extension, name)
