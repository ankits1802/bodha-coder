from __future__ import annotations

import re

from tests.infra.tofu import ROOT, local_value, read, variable

BUNDLE = re.compile(r"^ADD --checksum=sha256:[0-9a-f]{64} --chmod=644 (https://\S+) (\S+)$", re.MULTILINE)


def test_the_image_carries_the_pinned_rds_bundle_where_the_tasks_look_for_it() -> None:
    dockerfile = (ROOT / "backend" / "Dockerfile").read_text(encoding="utf-8")

    assert BUNDLE.findall(dockerfile) == [
        ("https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem", "/app/rds-global-bundle.pem")
    ]
    assert local_value(read("modules/app/tasks.tf"), "database_ca_file") == '"/app/rds-global-bundle.pem"'


def test_the_tasks_check_the_database_certificate_once_production_turns_it_on() -> None:
    tasks = read("modules/app/tasks.tf")

    assert (
        local_value(tasks, "database_tls_environment")
        == 'var.database_tls_verify ? [{ name = "DATABASE_CA_FILE", value = local.database_ca_file }] : []'
    )
    assert local_value(tasks, "shared_environment").endswith(", local.database_tls_environment)")
    assert "default" not in variable(read("envs/production/interface.tf"), "database_tls_verify")
