import pytest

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
ABBREVIATED_TEMPLATE = "\n".join(
    (
        "Physical Exam:",
        "Gen: NAD, well appearing",
        "HEENT: NCAT, MMM",
        "Neck: supple",
        "Cardio: RRR, no murmur",
        "Pulm: CTAB",
        "Abd: soft, NT/ND",
        "Extr: no edema",
        "MS: full ROM",
        "Derm: no rash",
        "Neuro: CN II-XII grossly intact",
        "Psych: appropriate mood",
        "Assessment: hypertension.",
    )
)
SHORT_LABELS = "\n".join(
    (
        "Exam:",
        "CV: RRR",
        "Resp: unlabored",
        "GI: soft",
        "GU: no CVA tenderness",
        "Skin: warm",
        "Ext: no edema",
        "MSK: normal gait",
        "Lymph: no adenopathy",
        "Heme: no bruising",
        "Endo: no thyromegaly",
        "Plan: follow up.",
    )
)
ONE_LINE_ROS = (
    "ROS: Constitutional negative for fever, eyes negative for vision change, ENT negative, cardiovascular negative "
    "for chest pain, respiratory negative for cough, GI negative for nausea, GU negative for dysuria, "
    "musculoskeletal negative, skin negative for rash, neuro negative, psych negative.\nPlan: rest."
)


def test_a_ros_that_names_no_system_is_minimal():
    measures = measure_documentation(
        "Chief complaint: cough.\nROS: All other systems reviewed and negative.\nPhysical exam:\nGeneral: alert.\n"
        "Assessment: bronchitis."
    )
    assert (measures.ros_systems, measures.ros_count, measures.ros_minimal) == ((), 0, True)
    assert measures.exam_systems == ("constitutional",)


def test_a_full_ros_is_not_minimal_and_its_system_lines_are_not_exam_systems():
    measures = measure_documentation(FULL_ROS)
    assert measures.ros_systems == (
        "constitutional",
        "eyes",
        "cardiovascular",
        "respiratory",
        "gastrointestinal",
        "genitourinary",
        "musculoskeletal",
        "skin",
        "neurological",
        "psychiatric",
    )
    assert (measures.ros_count, measures.ros_minimal) == (10, False)
    assert (measures.exam_systems, measures.exam_count) == (None, None)


def test_an_eleven_system_ros_of_38_words_on_one_line_is_not_minimal():
    measures = measure_documentation(ONE_LINE_ROS)
    assert measures.ros_systems == (
        "constitutional",
        "eyes",
        "ent",
        "cardiovascular",
        "respiratory",
        "gastrointestinal",
        "genitourinary",
        "musculoskeletal",
        "skin",
        "neurological",
        "psychiatric",
    )
    assert (measures.ros_count, measures.ros_minimal) == (11, False)


def test_four_systems_each_labelled_negative_are_four_systems_reviewed():
    measures = measure_documentation(
        "Review of Systems:\nConstitutional: Negative\nEyes: Negative\nCardiovascular: Negative\n"
        "Respiratory: Negative\nPhysical exam:\nGeneral: alert."
    )
    assert measures.ros_systems == ("constitutional", "eyes", "cardiovascular", "respiratory")
    assert (measures.ros_count, measures.ros_minimal) == (4, False)


def test_a_ros_written_as_symptoms_counts_the_systems_of_its_symptoms():
    three = measure_documentation("ROS: Denies fever, chills or weight loss. Denies chest pain or cough.\nPlan: rest.")
    one = measure_documentation("ROS: Negative except chest pain.\nPlan: rest.")
    general = measure_documentation("ROS: Negative. Denies pain.\nPlan: rest.")
    assert (three.ros_systems, three.ros_minimal) == (("constitutional", "cardiovascular", "respiratory"), False)
    assert (one.ros_systems, one.ros_minimal) == (("cardiovascular",), True)
    assert (general.ros_systems, general.ros_minimal) == ((), True)


def test_a_note_without_an_exam_or_a_ros_measures_neither_and_neither_is_minimal():
    measures = measure_documentation("Chief complaint: refill.\nAssessment: hypertension.\nPlan: continue lisinopril.")
    assert (measures.ros_systems, measures.ros_count, measures.ros_minimal) == (None, None, False)
    assert (measures.exam_systems, measures.exam_count, measures.exam_minimal) == (None, None, False)
    assert measures.vitals_only_systems == ()


def test_an_exam_the_note_defers_is_a_known_zero_and_not_minimal():
    measures = measure_documentation("Physical exam: deferred.\nAssessment: well.")
    assert (measures.exam_systems, measures.exam_count, measures.exam_minimal) == ((), 0, False)


def test_a_two_system_exam_whose_cardiovascular_line_holds_only_vital_signs():
    measures = measure_documentation(
        "Physical exam:\nGeneral: alert, no distress.\nCardiovascular: BP 130/80, HR 72\n"
        "Assessment: hypertension, stable."
    )
    assert measures.exam_systems == ("constitutional", "cardiovascular")
    assert (measures.exam_count, measures.exam_minimal, measures.vitals_only_systems) == (2, True, ("cardiovascular",))
    assert (measures.ros_systems, measures.ros_minimal) == (None, False)


def test_a_full_ten_system_exam_in_capitals_with_its_vital_signs_line_is_not_minimal():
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
    assert (measures.exam_count, measures.exam_minimal, measures.vitals_only_systems) == (10, False, ())


def test_a_vitals_line_inside_the_exam_names_no_system_even_split_at_its_commas():
    measures = measure_documentation(
        "Physical exam:\nVitals: BP 120/80, HR 70, Resp 16, heart rate 70\nGeneral: NAD\nAssessment: well."
    )
    assert measures.exam_systems == ("constitutional",)


def test_a_pulse_written_as_p_stays_in_the_exam_and_a_plan_written_as_p_ends_it():
    measures = measure_documentation(
        "Physical exam:\nBP: 120/80\nP: 72\nLungs: clear\nP: continue meds.\nHeart failure, stable."
    )
    assert measures.exam_systems == ("respiratory",)


@pytest.mark.parametrize(
    "header",
    [
        "Exam findings:",
        "Physical Findings:",
        "O:",
        "Objective/Exam:",
        "Physical Exam (limited):",
        "Physical Exam (abbreviated):",
        "Focused Exam:",
    ],
)
def test_each_exam_header_the_review_found_opens_the_exam_and_ends_the_ros(header):
    measures = measure_documentation(
        f"S: cough.\nROS: Denies cough.\n{header}\nGen: NAD\nPulm: CTAB\nA: Heart failure, stable."
    )
    assert measures.ros_systems == ("respiratory",)
    assert (measures.exam_systems, measures.exam_count) == (("constitutional", "respiratory"), 2)


def test_pe_with_a_colon_opens_the_exam():
    assert measure_documentation("PE:\nGeneral: NAD\nPlan: rest.").exam_systems == ("constitutional",)


def test_pe_in_a_problem_list_or_before_a_dash_is_a_diagnosis_not_an_exam():
    measures = measure_documentation(
        "Assessment and plan:\n- PE - on Eliquis\n- Heart failure, stable\n- Back: chronic pain\n"
        "PE - on Eliquis since May\nPlan: follow up."
    )
    assert (measures.exam_systems, measures.exam_count) == (None, None)


def test_a_template_of_abbreviated_labels_counts_ten_systems():
    measures = measure_documentation(ABBREVIATED_TEMPLATE)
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
    assert measures.exam_count == 10


def test_common_short_labels_name_their_systems_and_ext_msk_lymph_and_heme_count_once_each():
    measures = measure_documentation(SHORT_LABELS)
    assert measures.exam_systems == (
        "cardiovascular",
        "respiratory",
        "gastrointestinal",
        "genitourinary",
        "skin",
        "musculoskeletal",
        "hematologic/lymphatic",
        "endocrine",
    )


def test_an_exam_written_as_prose_with_commas_counts_each_system_without_colons():
    measures = measure_documentation(
        "Physical exam: General NAD, lungs clear, heart RRR, abdomen soft, extremities without edema, "
        "skin warm and dry, neuro intact.\nPlan: rest."
    )
    assert measures.exam_systems == (
        "constitutional",
        "respiratory",
        "cardiovascular",
        "gastrointestinal",
        "musculoskeletal",
        "skin",
        "neurological",
    )


def test_an_exam_the_ocr_joined_onto_one_line_splits_before_each_labelled_system():
    measures = measure_documentation(
        "PHYSICAL EXAM: General: alert, NAD HEENT: NCAT, PERRLA Neck: supple Lungs: CTA bilaterally "
        "Heart: RRR, no murmurs Abdomen: soft, non-tender Ext: no edema\nAssessment: stable."
    )
    assert measures.exam_systems == (
        "constitutional",
        "ent",
        "neck",
        "respiratory",
        "cardiovascular",
        "gastrointestinal",
        "musculoskeletal",
    )


def test_systems_deferred_not_examined_not_done_na_or_omitted_are_not_counted():
    measures = measure_documentation(
        "Physical exam:\nGeneral: alert.\nLungs: clear.\nGU: deferred\nNeuro: not examined\nAbd: N/A\n"
        "Skin: omitted\nPsych: not done\nAssessment: well."
    )
    assert (measures.exam_systems, measures.exam_count) == (("constitutional", "respiratory"), 2)


def test_a_system_examined_before_a_part_is_deferred_still_counts():
    measures = measure_documentation("Physical exam:\nAbdomen: soft, rectal deferred\nGU: deferred\nAssessment: well.")
    assert measures.exam_systems == ("gastrointestinal",)


def test_heent_counts_as_one_system_and_eyes_on_their_own_line_as_another():
    alone = measure_documentation("Exam:\nHEENT: PERRLA, oropharynx clear.\nNeck: Supple.\nPlan: follow up.")
    beside = measure_documentation(
        "Exam:\nHEENT: PERRLA, oropharynx clear.\nEyes: Conjunctivae normal.\nNeck: Supple.\nPlan: follow up."
    )
    joined = measure_documentation("Exam:\nHEENT/Neck: NCAT, supple.\nPlan: follow up.")
    assert (alone.exam_systems, alone.exam_count) == (("ent", "neck"), 2)
    assert (beside.exam_systems, beside.exam_count) == (("ent", "eyes", "neck"), 3)
    assert joined.exam_systems == ("ent", "neck")


def test_headers_in_capitals_with_or_without_colons_and_an_objective_before_the_exam():
    caps = measure_documentation(
        "REVIEW OF SYSTEMS: NEGATIVE.\nPHYSICAL EXAM:\nLUNGS: CLEAR.\nHEART: REGULAR.\nPLAN: REST."
    )
    soap = measure_documentation(
        "Objective:\nVitals: BP 120/80\nPhysical Exam -\nGeneral: well appearing.\nAbdomen: soft.\nAssessment: well."
    )
    assert (caps.ros_systems, caps.ros_minimal) == ((), True)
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


def test_the_measures_are_built_from_their_named_fields():
    short = DocumentationMeasures((), ("eyes",))
    unread_exam = DocumentationMeasures(("eyes", "ent"), None)
    deferred_exam = DocumentationMeasures(None, ())
    three = DocumentationMeasures(None, ("eyes", "ent", "neck"))
    assert (short.ros_count, short.ros_minimal, short.exam_count, short.exam_minimal) == (0, True, 1, True)
    assert (unread_exam.ros_minimal, unread_exam.exam_count, unread_exam.exam_minimal) == (False, None, False)
    assert (deferred_exam.ros_count, deferred_exam.ros_minimal, deferred_exam.exam_count) == (None, False, 0)
    assert (deferred_exam.exam_minimal, three.exam_minimal) == (False, False)


def test_letters_that_match_ascii_without_case_are_read_as_their_ascii_letters():
    measures = measure_documentation("Physıcal exam:\nLungſ: clear.\nAſſessment: well.")
    assert measures.exam_systems == ("respiratory",)
