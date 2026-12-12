from __future__ import annotations

import re
from collections.abc import Iterable

__all__ = [
    "DOSE",
    "MEASURES",
    "NUMBER",
    "RESPONSE_WORDS",
    "SYMPTOM_ASSESSED",
    "SYMPTOM_WORDS",
    "measured",
    "symptom_assessed",
    "without_words",
]

RESPONSE_WORDS = re.compile(
    r"\b(goal|control|uncontrol|tolerat|side effect|adverse|respon|improv|worse|better|resolv|relie|effective|"
    r"ineffective|asymptomatic)"
)
SYMPTOM_WORDS = re.compile(
    r"\b(symptom|upset|nausea|dizz|bleed|rash|drows|sedat|fatigue|cough|edema|swelling|pain|exacerbat|flare|"
    r"seizure|headache|constipat|diarrh|wheez|dyspnea|shortness of breath|agitat|sleep|mood|anxi|hallucinat|"
    r"hypoglyc|hyperglyc|episod)"
)
SYMPTOM_ASSESSED = re.compile(
    r"\b(no|not|denies|denied|without|free|none|negative|absent|less|fewer|more|increased|decreased|frequent|"
    r"occasional|rare|rarely|trace|mild|moderate|severe|persistent|ongoing|stable|well|minimal|recurrent|"
    r"intermittent)\b|\b\d+ (?:out of )?10\b"
)
MEASURES = re.compile(
    r"\b(bp|blood pressure|systolic|diastolic|heart rate|hr|pulse|spo2|oxygen|saturation|temperature|weight|a1c|"
    r"glucose|sugars?|inr|creatinine|egfr|gfr|potassium|sodium|tsh|t4|hemoglobin|hgb|ldl|lipids?|level|levels)\b"
)
DOSE = re.compile(r"\b\d+( \d+)? ?(mg|mcg|g|ml|units?|tablets?|tabs?|capsules?|puffs?|drops?|meq|iu)\b")
NUMBER = re.compile(r"\b\d+\b")


def without_words(text: str, words: Iterable[str]) -> str:
    for word in words:
        text = re.sub(rf"\b{re.escape(word)}\b", " ", text)
    return text


def measured(text: str) -> bool:
    return bool(MEASURES.search(text)) and bool(NUMBER.search(DOSE.sub(" ", text)))


def symptom_assessed(text: str) -> bool:
    return bool(SYMPTOM_WORDS.search(text)) and bool(SYMPTOM_ASSESSED.search(DOSE.sub(" ", text)))
