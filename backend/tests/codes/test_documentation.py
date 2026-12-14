from app.codes.documentation import DocumentationMeasures, measure_documentation

FULL_ROS = "\n".join(
    (
        "Review of Systems:",
        "Constitutional: no fever or chills.",
        "Eyes: no vision change.",
        "Cardiovascular: no chest pain or palpitations.",
        "Respiratory: no cough or wheeze.",
        "Gastrointestinal: no nausea or vomiting.",
        "Genitourinary: no dysuria.",
        "Musculoskeletal: no joint pain.",
        "Skin: no rash.",
        "Neurological: no headache.",
        "Psychiatric: no low mood.",
        "Assessment: well.",
    )
)
FULL_EXAM = "\n".join(
    (
        "PHYSICAL EXAMINATION",
        "Vitals: BP 128/76, HR 70, RR 16, SpO2 97% on room air, T 98.6 F.",
        "General: Alert, in no acute distress.",
        "HEENT: Normocephalic, atraumatic. PERRLA. Moist mucous membranes.",
        "Neck: Supple, no JVD.",
        "Cardiovascular: Regular rate and rhythm, no murmurs.",
        "Lungs: Clear to auscultation bilaterally.",
        "Abdomen: Soft, nontender, nondistended.",
        "Extremities: No edema.",
        "Skin: Warm and dry, no rashes.",
        "Neuro: Alert and oriented x3, no focal deficits.",
        "Psych: Normal mood and affect.",
        "ASSESSMENT AND PLAN:",
        "Hypertension, stable.",
    )
)


def test_a_one_line_ros_is_minimal():
    measures = measure_documentation(
        "Chief complaint: cough.\nROS: All other systems reviewed and negative.\nPhysical exam:\nGeneral: alert.\n"
        "Assessment: bronchitis."
    )
    assert (measures.ros_sentences, measures.ros_words, measures.ros_minimal) == (1, 6, True)
    assert measures.exam_systems == ("constitutional",)


def test_a_full_ros_is_not_minimal_and_its_system_lines_are_not_exam_systems():
    measures = measure_documentation(FULL_ROS)
    assert (measures.ros_sentences, measures.ros_words, measures.ros_minimal) == (10, 42, False)
    assert (measures.exam_systems, measures.exam_count) == (None, 0)


def test_a_ros_of_two_sentences_is_minimal_only_within_eight_words():
    short = measure_documentation("ROS: Negative. Denies pain.\nPlan: rest.")
    long = measure_documentation("ROS: Denies fever, chills or weight loss. Denies chest pain or cough.\nPlan: rest.")
    assert (short.ros_sentences, short.ros_words, short.ros_minimal) == (2, 3, True)
    assert (long.ros_sentences, long.ros_words, long.ros_minimal) == (2, 11, False)


def test_a_two_system_exam_whose_cardiovascular_line_holds_only_vital_signs():
    measures = measure_documentation(
        "Physical exam:\nGeneral: alert, no distress.\nCardiovascular: BP 130/80, HR 72\n"
        "Assessment: hypertension, stable."
    )
    assert measures.exam_systems == ("constitutional", "cardiovascular")
    assert (measures.exam_count, measures.vitals_only_systems) == (2, ("cardiovascular",))
    assert (measures.ros_sentences, measures.ros_minimal) == (None, False)


def test_a_full_ten_system_exam_in_capitals_with_its_vital_signs_line():
    measures = measure_documentation(FULL_EXAM)
    assert measures.exam_systems == (
        "constitutional",
        "ent",
        "neck",
        "cardiovascular",
        "respiratory",
        "gastrointestinal",
        "musculoskeletal",
        "skin",
        "neurological",
        "psychiatric",
    )
    assert (measures.exam_count, measures.vitals_only_systems) == (10, ())


def test_a_note_without_an_exam_or_a_ros_measures_neither():
    measures = measure_documentation("Chief complaint: refill.\nAssessment: hypertension.\nPlan: continue lisinopril.")
    assert (measures.ros_sentences, measures.exam_systems, measures.exam_count) == (None, None, 0)
    assert (measures.ros_minimal, measures.vitals_only_systems) == (False, ())


def test_heent_counts_as_one_system_and_eyes_on_their_own_line_as_another():
    alone = measure_documentation("Exam:\nHEENT: PERRLA, oropharynx clear.\nNeck: Supple.\nPlan: follow up.")
    beside = measure_documentation(
        "Exam:\nHEENT: PERRLA, oropharynx clear.\nEyes: Conjunctivae normal.\nNeck: Supple.\nPlan: follow up."
    )
    assert (alone.exam_systems, alone.exam_count) == (("ent", "neck"), 2)
    assert (beside.exam_systems, beside.exam_count) == (("ent", "eyes", "neck"), 3)


def test_headers_in_capitals_with_or_without_colons_and_an_objective_before_the_exam():
    caps = measure_documentation(
        "REVIEW OF SYSTEMS: NEGATIVE.\nPHYSICAL EXAM:\nLUNGS: CLEAR.\nHEART: REGULAR.\nPLAN: REST."
    )
    soap = measure_documentation(
        "Objective:\nVitals: BP 120/80\nPhysical Exam -\nGeneral: well appearing.\nAbdomen: soft.\nAssessment: well."
    )
    assert (caps.ros_sentences, caps.ros_minimal) == (1, True)
    assert caps.exam_systems == ("respiratory", "cardiovascular")
    assert soap.exam_systems == ("constitutional", "gastrointestinal")


def test_systems_are_read_at_the_start_of_a_line_or_a_sentence_only():
    measures = measure_documentation(
        "Physical exam: Lungs clear bilaterally. Heart regular rate. Back to baseline. "
        "Extremities: no edema, no skin breakdown.\nPlan: rest."
    )
    assert measures.exam_systems == ("respiratory", "cardiovascular", "musculoskeletal")


def test_an_exam_or_pe_inside_prose_opens_no_exam():
    measures = measure_documentation(
        "HPI: had a PE last year.\nExam was limited by agitation.\nAssessment: delirium, improving."
    )
    assert measures.exam_systems is None


def test_the_measures_are_built_from_their_three_named_fields():
    assert DocumentationMeasures(1, ("eyes",), ()).ros_minimal is True
    assert DocumentationMeasures(1, ("eyes",), ()).exam_count == 1
    assert DocumentationMeasures(3, None, ()).ros_minimal is False
    assert DocumentationMeasures(3, None, ()).exam_count == 0
    assert DocumentationMeasures(None, (), ()).ros_minimal is False
