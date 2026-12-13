from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from app.core.quotes import folded_text

__all__ = ["CONDITION_FILLER", "condition_key", "condition_stems", "same_condition"]

STEM_LENGTH = 6
MIN_CONDITION_WORD = 4
CONDITION_FILLER = frozenset(
    {
        "acute",
        "associated",
        "bilateral",
        "chronic",
        "classified",
        "complicated",
        "complication",
        "complications",
        "condition",
        "current",
        "disease",
        "disorder",
        "elsewhere",
        "encounter",
        "episode",
        "essential",
        "family",
        "history",
        "initial",
        "left",
        "long",
        "mild",
        "moderate",
        "other",
        "personal",
        "primary",
        "recurrent",
        "right",
        "secondary",
        "sequela",
        "severe",
        "single",
        "site",
        "specified",
        "stage",
        "status",
        "subsequent",
        "syndrome",
        "term",
        "type",
        "uncomplicated",
        "unspecified",
        "with",
        "without",
    }
)
STATE_WORDS = frozenset(
    {
        "on",
        "of",
        "the",
        "and",
        "exacerbation",
        "exacerbated",
        "flare",
        "decompensated",
        "compensated",
        "stable",
        "controlled",
        "uncontrolled",
        "poorly",
        "worsening",
        "improving",
        "systolic",
        "diastolic",
        "combined",
        "reduced",
        "preserved",
        "ejection",
        "fraction",
        "ef",
        "paroxysmal",
        "persistent",
        "permanent",
        "mellitus",
        "insulin",
        "dependent",
        "requiring",
    }
)
SYNONYMS: Mapping[str, frozenset[str]] = MappingProxyType(
    {
        "heart failure": frozenset(
            {"chf", "hf", "hfref", "hfpef", "hfmref", "heart failure", "congestive heart failure", "cardiac failure"}
        ),
        "hypertension": frozenset({"htn", "hypertension", "high blood pressure", "hypertensive"}),
        "diabetes": frozenset({"dm", "dm2", "t2dm", "t1dm", "dmii", "iddm", "niddm", "diabetes", "dm ii"}),
        "copd": frozenset({"copd", "obstructive pulmonary", "emphysema"}),
        "kidney disease": frozenset({"ckd", "kidney", "renal", "renal insufficiency", "esrd", "end renal"}),
        "atrial fibrillation": frozenset({"afib", "af", "a fib", "atrial fibrillation"}),
        "coronary artery disease": frozenset({"cad", "coronary artery", "ischemic heart"}),
        "hyperlipidemia": frozenset(
            {"hld", "hyperlipidemia", "dyslipidemia", "high cholesterol", "hypercholesterolemia"}
        ),
        "hypothyroidism": frozenset({"hypothyroidism", "hypothyroid"}),
        "depression": frozenset({"depression", "mdd", "major depressive", "depressive"}),
        "urinary tract infection": frozenset({"uti", "urinary tract infection"}),
        "pneumonia": frozenset({"pna", "pneumonia"}),
        "gerd": frozenset({"gerd", "gastroesophageal reflux", "reflux"}),
        "osteoarthritis": frozenset({"oa", "osteoarthritis", "degenerative joint"}),
        "dementia": frozenset({"dementia", "alzheimer", "alzheimers", "alzheimer s"}),
    }
)
KEY_OF = {phrase: key for key, phrases in SYNONYMS.items() for phrase in phrases}


def condition_key(name: str) -> str:
    words = [word for word in folded_text(name).split() if _kept(word)]
    phrase = " ".join(words)
    return KEY_OF.get(phrase, phrase)


def condition_stems(text: str) -> set[str]:
    return {
        word[:STEM_LENGTH]
        for word in folded_text(text).split()
        if word.isalpha() and len(word) >= MIN_CONDITION_WORD and word not in CONDITION_FILLER
    }


def same_condition(first: str, second: str) -> bool:
    first_key, second_key = condition_key(first), condition_key(second)
    if first_key and first_key == second_key:
        return True
    return bool(condition_stems(first_key) & condition_stems(second_key))


def _kept(word: str) -> bool:
    return word.isalnum() and word[0].isalpha() and word not in CONDITION_FILLER and word not in STATE_WORDS
