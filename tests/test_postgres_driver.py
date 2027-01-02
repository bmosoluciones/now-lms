"""Psycopg 3 URL compatibility and TLS settings."""
import pytest

from now_lms.config import corregir_url_base_datos


@pytest.mark.parametrize("scheme", ["postgres", "postgresql", "postgresql+pg8000", "postgresql+psycopg"])
def test_postgres_driver(scheme, monkeypatch):
    monkeypatch.delenv("DYNO", raising=False)
    suffix = "://user:p%40ss@db.example.org:5432/lms?sslmode=verify-full&connect_timeout=5"
    normalized = corregir_url_base_datos(scheme + suffix)
    assert normalized == "postgresql+psycopg" + suffix
    monkeypatch.setenv("DYNO", "web.1")
    assert corregir_url_base_datos(normalized) == normalized
    assert corregir_url_base_datos(scheme + "://host/db") == "postgresql+psycopg://host/db?sslmode=require"
