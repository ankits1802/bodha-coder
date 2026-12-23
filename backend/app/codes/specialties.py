from __future__ import annotations

from dataclasses import dataclass

__all__ = ["SPECIALTIES", "Specialty", "specialty_keyed", "specialty_named"]


@dataclass(frozen=True, slots=True)
class Specialty:
    key: str
    name: str
    cms_name: str | None
    covers: str


SPECIALTIES: tuple[Specialty, ...] = (
    Specialty(
        "addiction-medicine",
        "Addiction Medicine",
        "ADDICTION MEDICINE",
        "Psychiatric Evaluation, Psychotherapy, Therapy With Visit",
    ),
    Specialty(
        "allergy-immunology", "Allergy and Immunology", "ALLERGY/IMMUNOLOGY", "Allergy Testing, Allergy Shots, Drugs"
    ),
    Specialty("anesthesiology", "Anesthesiology", "ANESTHESIOLOGY", "Anesthesia, Birth, Postoperative Blocks"),
    Specialty(
        "audiology",
        "Audiology",
        "AUDIOLOGIST (BILLING INDEPENDENTLY)",
        "Hearing Tests, Balance Tests, Implants and Hearing Devices",
    ),
    Specialty(
        "bariatric-surgery",
        "Bariatric Surgery",
        "GENERAL SURGERY",
        "Weight-Loss Surgery, Band Care, Weight-Loss Procedures by Mouth",
    ),
    Specialty(
        "breast-surgical-oncology",
        "Breast Surgery and Surgical Oncology",
        "SURGICAL ONCOLOGY",
        "Breast Biopsy and Markers, Breast Surgery, Breast Rebuilding",
    ),
    Specialty(
        "cardiac-electrophysiology",
        "Cardiac Electrophysiology",
        "CARDIAC ELECTROPHYSIOLOGY",
        "Electrophysiology Studies and Ablation; Pacemakers, Defibrillators and Leads; Device Checks",
    ),
    Specialty(
        "cardiothoracic-surgery",
        "Cardiac and Thoracic Surgery",
        "CARDIAC SURGERY",
        "Heart Bypass, Heart Valves, Rhythm and Appendage",
    ),
    Specialty(
        "cardiology",
        "Cardiology",
        "CARDIOLOGY",
        "ECG and Rhythm Monitoring, Stress Tests and Heart Imaging, Vascular Ultrasound",
    ),
    Specialty("chiropractic", "Chiropractic", "CHIROPRACTIC", "Spinal Manipulation, Therapy Treatment, Modalities"),
    Specialty(
        "clinical-social-work-counseling",
        "Clinical Social Work and Counseling",
        "LICENSED CLINICAL SOCIAL WORKER",
        "Psychiatric Evaluation, Psychotherapy, Health Behavior",
    ),
    Specialty(
        "colorectal-surgery",
        "Colon and Rectal Surgery",
        "COLORECTAL SURGERY (FORMERLY PROCTOLOGY)",
        "Office Anal Care, Anal Surgery, Scopes",
    ),
    Specialty(
        "critical-care",
        "Critical Care",
        "CRITICAL CARE (INTENSIVISTS)",
        "Ventilator and Airway Care; Lines, Tubes and Emergency Procedures; Bedside Tests",
    ),
    Specialty("dermatology", "Dermatology", "DERMATOLOGY", "Skin Biopsy, Shave Removal and Skin Tags, Benign Excision"),
    Specialty("diagnostic-radiology", "Diagnostic Radiology", "DIAGNOSTIC RADIOLOGY", "Plain X-Rays, CT, MRI"),
    Specialty(
        "otolaryngology",
        "Ear, Nose and Throat",
        "OTOLARYNGOLOGY",
        "Ear Procedures, Hearing and Balance Tests, Nose and Sinus Office Care",
    ),
    Specialty(
        "emergency-medicine",
        "Emergency Medicine",
        "EMERGENCY MEDICINE",
        "Emergency Visits, Critical Care and Resuscitation, Access Lines",
    ),
    Specialty("endocrinology", "Endocrinology", "ENDOCRINOLOGY", "Glucose Monitoring and Pumps, Thyroid, Bone"),
    Specialty(
        "family-medicine",
        "Family Medicine",
        "FAMILY PRACTICE",
        "Medicare Wellness and Counseling, Care Management, Home Health Oversight",
    ),
    Specialty(
        "gastroenterology",
        "Gastroenterology",
        "GASTROENTEROLOGY",
        "Upper Endoscopy, Bile Duct Endoscopy, Colonoscopy and Lower Endoscopy",
    ),
    Specialty("general-surgery", "General Surgery", "GENERAL SURGERY", "Skin and Soft Tissue, Breast, Hernia"),
    Specialty(
        "geriatrics-nursing-facility",
        "Geriatrics and Nursing Facility Care",
        "GERIATRIC MEDICINE",
        "Wellness, Memory and Planning; Care Management; Home Health and Hospice Oversight",
    ),
    Specialty("hand-surgery", "Hand Surgery", "HAND SURGERY", "Injections, Nerve Surgery, Tendon Surgery"),
    Specialty(
        "hematology-oncology",
        "Hematology and Oncology",
        "HEMATOLOGY/ONCOLOGY",
        "Complex Drug and Chemotherapy Administration, Bone Marrow and Blood Procedures, Tests",
    ),
    Specialty(
        "hospital-medicine",
        "Hospital Medicine",
        "HOSPITALIST",
        "First Hospital Visits, Later Hospital Visits, Same-Day Stay and Discharge",
    ),
    Specialty(
        "infectious-disease",
        "Infectious Disease",
        "INFECTIOUS DISEASE",
        "Infection Specialist Add-On; Telephone, Online and Record Consults; HIV Prevention",
    ),
    Specialty(
        "internal-medicine",
        "Internal Medicine",
        "INTERNAL MEDICINE",
        "Medicare Wellness and Counseling, Care Management, Home Health Oversight",
    ),
    Specialty(
        "interventional-cardiology",
        "Interventional Cardiology",
        "INTERVENTIONAL CARDIOLOGY",
        "Coronary Intervention, Heart Catheterization, Structural Heart Procedures",
    ),
    Specialty(
        "interventional-radiology",
        "Interventional Radiology",
        "INTERVENTIONAL RADIOLOGY",
        "Biopsy and Drainage, Tubes and Drains, Central Venous Devices",
    ),
    Specialty(
        "medical-genetics",
        "Medical Genetics",
        "MEDICAL GENETICS AND GENOMICS",
        "Genetic Counseling, Chromosome Tests, Gene Tests",
    ),
    Specialty("nephrology", "Nephrology", "NEPHROLOGY", "Monthly Dialysis Care, Dialysis Treatments, Dialysis Access"),
    Specialty(
        "neurology",
        "Neurology",
        "NEUROLOGY",
        "Nerve and Muscle Tests, Brain Wave Tests, Toxin Injections and Nerve Blocks",
    ),
    Specialty("neurosurgery", "Neurosurgery", "NEUROSURGERY", "Skull and Brain, Focused Radiation, Brain Vessels"),
    Specialty(
        "nuclear-medicine",
        "Nuclear Medicine",
        "NUCLEAR MEDICINE",
        "Heart Scans, Organ and Bone Scans, Tomographic and PET Scans",
    ),
    Specialty(
        "nurse-midwife",
        "Nurse Midwife",
        "CERTIFIED NURSE MIDWIFE (EFFECTIVE JULY 1, 1988)",
        "Maternity, Gynecology, Injections",
    ),
    Specialty(
        "nurse-practitioner",
        "Nurse Practitioner",
        "NURSE PRACTITIONER",
        "Office Visits, Hospital Visits, Nursing Facility Visits",
    ),
    Specialty(
        "nutrition",
        "Nutrition",
        "REGISTERED DIETICIAN/NUTRITION PROFESSIONAL",
        "Nutrition Therapy, Diabetes and Weight",
    ),
    Specialty(
        "obstetrics-gynecology",
        "Obstetrics and Gynecology",
        "OBSTETRICS/GYNECOLOGY",
        "Pregnancy Packages, Pregnancy Care, Pregnancy and Pelvic Ultrasound",
    ),
    Specialty(
        "occupational-medicine",
        "Occupational Medicine",
        None,
        "Work and Disability Exams, Preventive and Fitness Visits, Injury Care",
    ),
    Specialty(
        "occupational-therapy",
        "Occupational Therapy",
        "OCCUPATIONAL THERAPIST IN PRIVATE PRACTICE",
        "Therapy Evaluation, Therapy Treatment, Cognitive Treatment",
    ),
    Specialty("ophthalmology", "Ophthalmology", "OPHTHALMOLOGY", "Eye Visits, Eye Tests, Cataract"),
    Specialty("optometry", "Optometry", "OPTOMETRY", "Eye Examinations, Eye Tests, Eye Procedures and Lenses"),
    Specialty(
        "oral-maxillofacial-surgery",
        "Oral and Maxillofacial Surgery",
        "MAXILLOFACIAL SURGERY",
        "Jaw and Face Fractures, Jaw Surgery, Jaw Joint",
    ),
    Specialty(
        "spine-surgery", "Orthopedic Spine Surgery", "ORTHOPEDIC SURGERY", "Decompression, Fusion, Hardware and Grafts"
    ),
    Specialty(
        "orthopedic-surgery",
        "Orthopedic Surgery",
        "ORTHOPEDIC SURGERY",
        "Injections, Fracture Care Without Surgery, Fracture Surgery",
    ),
    Specialty(
        "pain-management",
        "Pain Management",
        "PAIN MANAGEMENT",
        "Epidural Injections, Facet and Sacroiliac Procedures, Nerve Blocks",
    ),
    Specialty(
        "palliative-care",
        "Palliative Care and Hospice",
        "HOSPICE AND PALLIATIVE CARE",
        "Planning and Family Support, Care Management and Oversight",
    ),
    Specialty(
        "pathology",
        "Pathology",
        "PATHOLOGY",
        "Surgical Pathology, Stains and Markers, During Surgery and Referred Cases",
    ),
    Specialty("pediatrics", "Pediatrics", "PEDIATRIC MEDICINE", "Vaccine Administration, Vaccines, Screening Tools"),
    Specialty(
        "physical-medicine-rehabilitation",
        "Physical Medicine and Rehabilitation",
        "PHYSICAL MEDICINE AND REHABILITATION",
        "Nerve and Muscle Testing, Spasticity Injections, Botulinum Toxin",
    ),
    Specialty(
        "physical-therapy",
        "Physical Therapy",
        "PHYSICAL THERAPIST IN PRIVATE PRACTICE",
        "Therapy Evaluation, Therapy Treatment, Modalities",
    ),
    Specialty(
        "physician-assistant",
        "Physician Assistant",
        "PHYSICIAN ASSISTANT",
        "Office Visits, Hospital Visits, Nursing Facility Visits",
    ),
    Specialty(
        "plastic-surgery",
        "Plastic and Reconstructive Surgery",
        "PLASTIC AND RECONSTRUCTIVE SURGERY",
        "Skin Biopsy and Lesion Removal, Repairs, Local Flaps",
    ),
    Specialty("podiatry", "Podiatry", "PODIATRY", "Routine and Diabetic Foot Care, Nail Procedures, Wound Care"),
    Specialty(
        "preventive-medicine",
        "Preventive Medicine",
        "PREVENTIVE MEDICINE",
        "Medicare Wellness, Counseling, Heart Risk Programs",
    ),
    Specialty("psychiatry", "Psychiatry", "PSYCHIATRY", "Psychiatric Evaluation, Psychotherapy, Therapy With Visit"),
    Specialty(
        "psychology",
        "Psychology",
        "CLINICAL PSYCHOLOGIST",
        "Psychiatric Evaluation, Psychotherapy, Psychological Testing",
    ),
    Specialty(
        "pulmonology",
        "Pulmonology",
        "PULMONARY DISEASE",
        "Ventilator and Airway Care, Lung Function Tests, Breathing Treatments and Training",
    ),
    Specialty(
        "radiation-oncology",
        "Radiation Oncology",
        "RADIATION ONCOLOGY",
        "Planning, Treatment Delivery, Treatment Management",
    ),
    Specialty(
        "rheumatology", "Rheumatology", "RHEUMATOLOGY", "Joint and Soft Tissue Injections, Bone Density, Blood Tests"
    ),
    Specialty("sleep-medicine", "Sleep Medicine", "SLEEP MEDICINE", "Lab Sleep Studies, Home Sleep Tests, Treatment"),
    Specialty(
        "speech-therapy",
        "Speech-Language Pathology",
        "SPEECH LANGUAGE PATHOLOGISTS",
        "Speech and Language, Swallowing, Speech Devices",
    ),
    Specialty(
        "sports-medicine",
        "Sports Medicine",
        "SPORTS MEDICINE",
        "Joint and Soft Tissue Injections, Injected Drugs, Knee Gel",
    ),
    Specialty("urgent-care", "Urgent Care", None, "Urgent Care Codes, Wound Repair, Skin Procedures"),
    Specialty("urology", "Urology", "UROLOGY", "Bladder Tests and Tubes, Bladder and Ureter Scopes, Prostate Biopsy"),
    Specialty(
        "vascular-surgery", "Vascular Surgery", "VASCULAR SURGERY", "Vascular Lab, Vein Treatment, Leg Artery Treatment"
    ),
    Specialty("wound-care", "Wound Care", None, "Debridement, Vacuum Dressings, Skin Substitutes"),
)
_BY_KEY = {specialty.key: specialty for specialty in SPECIALTIES}
_BY_NAME = {specialty.name.casefold(): specialty for specialty in SPECIALTIES}


def specialty_named(text: str | None) -> Specialty | None:
    return _BY_NAME.get(" ".join(text.split()).casefold()) if text else None


def specialty_keyed(key: str) -> Specialty | None:
    return _BY_KEY.get(key)
