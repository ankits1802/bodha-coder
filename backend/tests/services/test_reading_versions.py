from app.models import Analysis
from app.services.reading_versions import is_outdated, version_parts


def test_versions_compare_as_numbers_not_as_text():
    assert version_parts("2026.12.10") == (2026, 12, 10)
    assert version_parts("2026.12.10") > version_parts("2026.12.3")  # type: ignore[operator]
    assert [version_parts(value) for value in ("test", "", None, "2026.12.x")] == [None, None, None, None]


def test_only_a_reading_with_a_known_older_version_is_outdated():
    def read_with(version: str | None) -> Analysis:
        return Analysis(prompt_version=version, report={})

    assert is_outdated(read_with("2026.12.3"), live="2026.12.10") is True
    assert is_outdated(read_with("2026.12.10"), live="2026.12.10") is False
    assert is_outdated(read_with("2027.1.1"), live="2026.12.10") is False
    assert is_outdated(read_with("test"), live="2026.12.10") is False
    assert is_outdated(read_with(None), live="2026.12.10") is False
    assert is_outdated(Analysis(prompt_version="2026.1.1", report=None), live="2026.12.10") is False
    assert is_outdated(None, live="2026.12.10") is False
