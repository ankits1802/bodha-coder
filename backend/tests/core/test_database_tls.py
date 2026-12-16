from __future__ import annotations

import ssl
from pathlib import Path

import pytest

from app.core import db
from app.core.config import Settings, get_settings
from app.core.database_tls import tls_connect_args
from tests.saml_idp import idp_keys


def _settings(ca_file: str) -> Settings:
    return get_settings().model_copy(update={"database_ca_file": ca_file})


@pytest.fixture
def ca_file(tmp_path: Path) -> Path:
    path = tmp_path / "rds-ca.pem"
    path.write_text(idp_keys(common_name="rds-ca.example.com").pem, encoding="ascii")
    return path


def test_without_a_ca_file_the_database_url_alone_decides_the_connection() -> None:
    assert tls_connect_args(_settings("")) == {}


def test_a_ca_file_makes_the_driver_check_the_certificate_and_the_host_name(ca_file: Path) -> None:
    context = tls_connect_args(_settings(str(ca_file)))["ssl"]

    assert context.verify_mode is ssl.CERT_REQUIRED
    assert context.check_hostname is True
    assert context.cert_store_stats()["x509"] == 1


def test_a_missing_ca_file_stops_the_process_instead_of_connecting_unchecked(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        tls_connect_args(_settings(str(tmp_path / "missing.pem")))


def test_the_engine_hands_the_checked_context_to_the_driver(ca_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    built: dict[str, object] = {}
    monkeypatch.setattr(db, "create_async_engine", lambda url, **options: built.update(options, url=url))
    settings = _settings(str(ca_file))

    db.build_engine(settings)

    assert built["url"] == settings.database_url
    assert built["connect_args"]["ssl"].verify_mode is ssl.CERT_REQUIRED


def test_the_engine_passes_nothing_extra_while_the_setting_is_blank(monkeypatch: pytest.MonkeyPatch) -> None:
    built: dict[str, object] = {}
    monkeypatch.setattr(db, "create_async_engine", lambda url, **options: built.update(options, url=url))

    db.build_engine(_settings(""))

    assert built["connect_args"] == {}
