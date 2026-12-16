from __future__ import annotations

import re

from tests.infra.tofu import TOFU, data, local_value, module, read, resource, variable

ISOLATION = "modules/data/isolation.tf"
ROLE = re.compile(r'resource "aws_iam_role" "\w+" \{\s*name\s*= ([^\n]+)\n')
POLICY_CHANGES = {
    "kms:*",
    "kms:PutKeyPolicy",
    "s3:*",
    "s3:PutBucketPolicy",
    "s3:DeleteBucketPolicy",
    "secretsmanager:*",
    "secretsmanager:PutResourcePolicy",
    "secretsmanager:DeleteResourcePolicy",
}


def _role_suffixes() -> set[str]:
    function_name = local_value(read("modules/intake/main.tf"), "function_name")
    names = [
        name
        for path in sorted(TOFU.rglob("*.tf"))
        if ".terraform" not in path.parts
        for name in ROLE.findall(path.read_text(encoding="utf-8"))
    ]
    resolved = [function_name if name == "local.function_name" else name for name in names]
    return {re.fullmatch(r'"\$\{var\.name\}-([a-z-]+)"', name).group(1) for name in resolved}


def test_every_bodha_role_is_on_the_phi_allow_list() -> None:
    allowed = set(re.findall(r'"([a-z-]+)"', local_value(read(ISOLATION), "bodha_roles")))

    assert _role_suffixes() == allowed
    assert allowed == {"execution", "app", "plain", "backup", "deploy", "ses-intake", "ses-receipt", "break-glass"}


def test_the_deny_spares_aws_services_other_accounts_and_service_linked_roles() -> None:
    isolation = read(ISOLATION)
    conditions = local_value(isolation, "outside_bodha")

    assert '{ test = "StringNotLike", variable = "aws:PrincipalArn", values = local.bodha_principals }' in conditions
    assert '{ test = "Bool", variable = "aws:PrincipalIsAWSService", values = ["false"] }' in conditions
    assert '{ test = "StringEquals", variable = "aws:PrincipalAccount", values = [var.account_id] }' in conditions
    assert '["arn:aws:iam::${var.account_id}:role/aws-service-role/*"]' in local_value(isolation, "bodha_principals")


def test_the_keys_the_documents_and_the_secrets_refuse_data_actions_outside_bodha() -> None:
    storage = read("modules/data/storage.tf")
    isolation = read(ISOLATION)

    for document, actions in (("key", "key"), ("documents", "bucket")):
        policy = data(storage, "aws_iam_policy_document", document)
        assert "for_each = local.isolation" in policy
        assert f"actions   = local.isolated_actions.{actions}" in policy
        assert "for_each = local.outside_bodha" in policy
    secret = data(isolation, "aws_iam_policy_document", "secret")
    assert "actions   = local.isolated_actions.secret" in secret
    assert "for_each = local.outside_bodha" in secret
    assert "toset(local.secret_names)" in resource(isolation, "aws_secretsmanager_secret_policy", "this")
    assert "policy                   = data.aws_iam_policy_document.key.json" in read("modules/data/signing.tf")


def test_the_denied_actions_read_or_write_data_and_never_change_a_policy() -> None:
    listed = set(re.findall(r'"([a-z0-9]+:[A-Za-z*]+)"', local_value(read(ISOLATION), "isolated_actions")))

    assert {
        "kms:Decrypt",
        "kms:GenerateDataKey*",
        "s3:GetObject*",
        "s3:PutObject*",
        "secretsmanager:GetSecretValue",
    } <= listed
    assert listed.isdisjoint(POLICY_CHANGES)


def test_the_isolation_waits_for_its_switch_and_keeps_whoever_runs_tofu() -> None:
    assert "default" not in variable(read("envs/production/interface.tf"), "phi_isolation")
    assert local_value(read(ISOLATION), "isolation") == 'var.phi_isolation ? ["on"] : []'
    assert re.search(
        r"phi_principals\s+= concat\(var\.operator_arns, \[data\.aws_iam_session_context\.current\.issuer_arn\]\)\n",
        module(read("envs/production/main.tf"), "data"),
    )


def test_the_operator_may_change_or_delete_only_bodha_tagged_edge_resources() -> None:
    edge = data(read("bootstrap/main.tf"), "aws_iam_policy_document", "edge")
    statements = re.split(r"\n  statement \{", edge)[1:]
    tagged = [
        text for text in statements if 'variable = "aws:ResourceTag/Project"' in text and '["bodha-coder"]' in text
    ]
    restricted = {
        "cloudfront:UpdateDistribution",
        "cloudfront:DeleteDistribution",
        "cloudfront:DeleteVpcOrigin",
        "ses:DeleteEmailIdentity",
        "ses:DeleteConfigurationSet",
        "acm:DeleteCertificate",
        "backup:DeleteBackupVault",
        "backup:DeleteBackupVaultLockConfiguration",
        "backup:DeleteBackupPlan",
    }

    assert len(tagged) == 4
    for action in restricted:
        holders = [text for text in statements if f'"{action}"' in text]
        assert holders, action
        assert all(text in tagged for text in holders), action
