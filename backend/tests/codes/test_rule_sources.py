import pytest

from app.codes.rule_sources import RULE_SOURCES, UnknownRule, mdm_rule, rule_source


def test_every_mdm_table_row_has_a_citation_to_the_ama_guidelines():
    for element in ("problems", "data", "risk"):
        for level in ("Straightforward", "Low", "Moderate", "High"):
            cited = rule_source(mdm_rule(element, level))
            assert cited.source.startswith("AMA CPT Evaluation and Management")
            assert cited.section.startswith("Table 1, Levels of Medical Decision Making")
            assert cited.section.endswith(level)


def test_a_rule_carries_its_title_source_section_and_link():
    assert rule_source("icd.uncertain").as_json() == {
        "id": "icd.uncertain",
        "title": "Uncertain diagnoses are not coded",
        "source": "ICD-10-CM Official Guidelines for Coding and Reporting",
        "section": "Section IV.H",
        "url": "https://www.cms.gov/medicare/coding-billing/icd-10-codes",
    }
    assert rule_source("em.nursing_facility").section == "§30.6.13 Nursing facility visits"
    assert rule_source("em.guide").source == "MLN006764 Evaluation and Management Services Guide"


def test_every_rule_names_its_source_and_section_and_official_links_use_https():
    for rule_id, rule in RULE_SOURCES.items():
        assert rule.id == rule_id
        assert rule.title and rule.source and rule.section
        assert rule.url == "" or rule.url.startswith("https://")


def test_an_unknown_rule_is_refused():
    with pytest.raises(UnknownRule):
        rule_source("mdm.problems.extreme")
