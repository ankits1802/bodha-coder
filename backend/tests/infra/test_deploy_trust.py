from __future__ import annotations

import re

from tests.infra.tofu import data, module, read

CONDITION = re.compile(r'condition \{\s*test\s*= "(\w+)"\s*variable = "([^"]+)"\s*values\s*= \[([^\]]*)\]')


def test_only_a_production_job_on_main_may_assume_the_deploy_role() -> None:
    trust = data(read("modules/deploy/main.tf"), "aws_iam_policy_document", "trust")

    assert set(CONDITION.findall(trust)) == {
        ("StringEquals", "token.actions.githubusercontent.com:aud", '"sts.amazonaws.com"'),
        (
            "StringEquals",
            "token.actions.githubusercontent.com:sub",
            '"${var.github_subject_prefix}:environment:${var.github_environment}"',
        ),
        ("StringEquals", "token.actions.githubusercontent.com:ref", "var.github_ref"),
    }


def test_production_pins_the_deploy_role_to_the_main_branch() -> None:
    deploy = module(read("envs/production/main.tf"), "deploy")

    assert re.search(r'github_ref\s+= "refs/heads/main"\n', deploy)
    assert re.search(r"github_environment\s+= local\.environment\n", deploy)
