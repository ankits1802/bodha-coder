from __future__ import annotations

import re

from app.adapters.gemini_failures import SCHEMA_FALLBACK_WARNING
from app.core.config import IN_REQUEST_MODEL_SECONDS
from app.services.audit_heads import BROKEN_CHAINS_METRIC
from app.services.file_reads import FILE_READ_REFUSED
from tests.infra.tofu import TOFU, resource

WATCH = TOFU / "modules" / "watch" / "main.tf"
EDGE = TOFU / "modules" / "app" / "edge.tf"


def _local(text: str, name: str) -> str:
    found = re.search(rf'^\s*{name}\s*=\s*"([^"]*)"', text, re.MULTILINE)
    assert found is not None, f"local {name} is missing from {WATCH.name}"
    return found.group(1)


def test_the_refusal_filter_counts_a_read_sent_again_and_a_file_not_read() -> None:
    text = WATCH.read_text(encoding="utf-8")
    log_filter = resource(text, "aws_cloudwatch_log_metric_filter", "schema_fallback")

    assert _local(text, "schema_fallback") == SCHEMA_FALLBACK_WARNING
    assert _local(text, "file_read_refused") == FILE_READ_REFUSED
    for name in ("schema_fallback", "file_read_refused"):
        assert f'($.message = \\"${{local.{name}}}*\\")' in log_filter
    assert re.search(r'model_callers\s*=\s*\["api", "worker", "reader"\]', text)


def test_the_schema_fallback_alarm_tells_the_same_people_as_the_other_alarms() -> None:
    alarm = resource(WATCH.read_text(encoding="utf-8"), "aws_cloudwatch_metric_alarm", "schema_fallback")

    assert "metric_name         = local.schema_fallback_metric" in alarm
    assert "alarm_actions       = [aws_sns_topic.alerts.arn]" in alarm
    assert 'comparison_operator = "GreaterThanThreshold"' in alarm


def test_the_audit_alarm_reads_the_metric_the_daily_check_writes() -> None:
    text = (TOFU / "modules" / "watch" / "audit.tf").read_text(encoding="utf-8")

    for name in ("audit_chain_broken", "audit_check_silent"):
        assert f'metric_name         = "{BROKEN_CHAINS_METRIC}"' in resource(text, "aws_cloudwatch_metric_alarm", name)


def test_a_model_call_inside_a_request_ends_before_cloudfront_stops_waiting_for_the_origin() -> None:
    found = re.search(r"origin_read_timeout\s*=\s*(\d+)", EDGE.read_text(encoding="utf-8"))

    assert found is not None
    assert (IN_REQUEST_MODEL_SECONDS, int(found.group(1))) == (45, 60)
