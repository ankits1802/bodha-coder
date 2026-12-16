from __future__ import annotations

import re

from tests.infra.tofu import data, read, resource

EDGE = "modules/app/edge.tf"
SECURITY_POLICY = r"response_headers_policy_id\s+= aws_cloudfront_response_headers_policy\.security\.id\n"


def test_cloudfront_tells_browsers_to_keep_to_https_for_a_year() -> None:
    policy = resource(read(EDGE), "aws_cloudfront_response_headers_policy", "security")

    assert re.search(r"access_control_max_age_sec = 31536000\n", policy)
    assert re.search(r"include_subdomains\s+= true\n", policy)
    assert re.search(r"preload\s+= false\n", policy)
    assert re.search(r"override\s+= true\n", policy)


def test_both_cache_behaviours_send_the_security_headers() -> None:
    distribution = resource(read(EDGE), "aws_cloudfront_distribution", "this")

    assert len(re.findall(SECURITY_POLICY, distribution)) == 2


def test_the_operator_may_create_and_change_response_headers_policies_but_not_delete_them() -> None:
    edge_policy = data(read("bootstrap/main.tf"), "aws_iam_policy_document", "edge")

    for action in ("Create", "Get", "Update"):
        assert f'"cloudfront:{action}ResponseHeadersPolicy"' in edge_policy
    assert '"cloudfront:ListResponseHeadersPolicies"' in edge_policy
    assert "DeleteResponseHeadersPolicy" not in edge_policy
