from app.codes.documentation import measure_documentation


def test_an_exam_of_findings_without_labels_counts_the_system_of_each_finding():
    measures = measure_documentation(
        "Physical exam\nNo distress. Mildly prolonged expiration, no wheeze or crackles. Heart regular. No edema.\n"
        "Assessment and plan\n1. COPD, stable."
    )
    assert measures.exam_systems == ("constitutional", "respiratory", "cardiovascular")
    assert (measures.exam_count, measures.exam_minimal, measures.vitals_only_systems) == (3, False, ())


def test_a_whole_exam_in_prose_counts_thirteen_systems_from_its_findings():
    measures = measure_documentation(
        "Physical exam: Well-appearing, in no acute distress. PERRL. Moist mucous membranes. Supple, no JVD. "
        "Clear to auscultation bilaterally, no wheezes. Regular rate and rhythm, no murmurs. Soft, nondistended, "
        "normal bowel sounds. No CVA tenderness. Full range of motion. Warm and dry, no rashes. Alert and oriented, "
        "cranial nerves intact. Normal mood and affect. No lymphadenopathy.\nAssessment: well."
    )
    assert measures.exam_systems == (
        "constitutional",
        "eyes",
        "ent",
        "neck",
        "respiratory",
        "cardiovascular",
        "gastrointestinal",
        "genitourinary",
        "musculoskeletal",
        "skin",
        "neurological",
        "psychiatric",
        "hematologic/lymphatic",
    )


def test_a_finding_the_note_says_was_not_assessed_adds_no_system():
    measures = measure_documentation("Physical exam: No distress. Pupils not assessed.\nAssessment: well.")
    assert measures.exam_systems == ("constitutional",)


def test_a_finding_under_a_system_label_stays_with_that_system():
    measures = measure_documentation("Physical exam:\nHEENT: PERRLA, mucous membranes moist.\nPlan: rest.")
    assert measures.exam_systems == ("ent",)


def test_heart_rate_and_breaths_per_minute_are_vital_signs_not_a_heart_exam():
    vitals = measure_documentation(
        "Physical exam:\nHeart Rate: 72 Beats/Min\nRespirations: 16 Breaths/Min\nGENERAL: normal appearance\n"
        "Assessment: well."
    )
    labelled = measure_documentation(
        "Physical exam:\nGeneral: no distress.\nCardiovascular: HR 72 beats/min\nAssessment: well."
    )
    described = measure_documentation("Physical exam:\nHeart rate regular, no murmur.\nAssessment: well.")
    assert (vitals.exam_systems, vitals.vitals_only_systems) == (("constitutional",), ())
    assert (labelled.exam_systems, labelled.vitals_only_systems) == (
        ("constitutional", "cardiovascular"),
        ("cardiovascular",),
    )
    assert described.exam_systems == ("cardiovascular",)
