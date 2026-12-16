from __future__ import annotations

import re

from tests.infra.tofu import data, read, resource, variable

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


def test_the_load_balancer_answers_https_with_the_site_certificate() -> None:
    edge = read(EDGE)
    listener = resource(edge, "aws_lb_listener", "https")
    rule = resource(edge, "aws_lb_listener_rule", "api_https")

    assert re.search(r'port\s+= 443\n\s+protocol\s+= "HTTPS"\n', listener)
    assert re.search(r'ssl_policy\s+= "ELBSecurityPolicy-TLS13-1-2-2021-06"\n', listener)
    assert re.search(r"certificate_arn\s+= local\.edge_certificate\n", listener)
    assert "listener_arn = aws_lb_listener.https[0].arn" in rule
    assert 'values = ["/api/*"]' in rule
    assert "target_group_arn = aws_lb_target_group.api.arn" in rule


def test_cloudfront_reaches_the_load_balancer_over_https_once_edge_https_is_on() -> None:
    edge = read(EDGE)
    origin = resource(edge, "aws_cloudfront_vpc_origin", "https")
    distribution = resource(edge, "aws_cloudfront_distribution", "this")

    assert 'origin_protocol_policy = "https-only"' in origin
    assert re.search(
        r"vpc_origin_id\s+= var\.edge_https \? one\(aws_cloudfront_vpc_origin\.https\[\*\]\.id\) "
        r": aws_cloudfront_vpc_origin\.this\.id\n",
        distribution,
    )
    assert len(re.findall(r"origin_request_policy_id\s+= local\.forward_all_viewers\n", distribution)) == 2
    assert re.search(
        r"from_port\s+= 443\n", resource(edge, "aws_vpc_security_group_ingress_rule", "alb_https_from_cloudfront")
    )


def test_the_web_server_calls_the_api_at_the_public_https_address_once_edge_https_is_on() -> None:
    tasks = read("modules/app/tasks.tf")

    assert (
        '{ name = "BACKEND_URL", value = var.edge_https ? local.app_url : "http://${aws_lb.this.dns_name}" }' in tasks
    )
    assert "default" not in variable(read("envs/production/interface.tf"), "edge_https")
