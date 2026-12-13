from __future__ import annotations

import re

from app.core.quotes import folded_text

__all__ = ["GENERIC_DRUG_WORDS", "drug_name_words", "is_named_drug", "is_condition_or_class"]

GENERIC_DRUG_WORDS = frozenset(
    {
        "all medications",
        "current",
        "current medications",
        "current meds",
        "current regimen",
        "current therapy",
        "drug",
        "drugs",
        "home medications",
        "home meds",
        "med",
        "medication",
        "medications",
        "medicine",
        "medicines",
        "meds",
        "regimen",
        "same",
        "same medications",
        "therapy",
    }
)
PLACEHOLDER_WORDS = frozenset(
    {
        "above",
        "all",
        "changes",
        "continue",
        "home",
        "list",
        "listed",
        "no",
        "noted",
        "previous",
        "prior",
        "review",
        "reviewed",
        "unchanged",
        "usual",
    }
)
UNIT_WORDS = frozenset(
    {"mg", "mcg", "g", "gm", "gram", "grams", "ml", "l", "unit", "units", "u", "iu", "meq", "mmol", "puff", "puffs"}
)
FORM_WORDS = frozenset(
    {
        "tab",
        "tabs",
        "tablet",
        "tablets",
        "cap",
        "caps",
        "capsule",
        "capsules",
        "er",
        "xr",
        "sr",
        "xl",
        "cr",
        "la",
        "dr",
        "ec",
        "ir",
        "cd",
        "odt",
        "hcl",
        "extended",
        "delayed",
        "immediate",
        "sustained",
        "controlled",
        "modified",
        "release",
        "chewable",
        "solution",
        "suspension",
        "syrup",
        "elixir",
        "liquid",
        "cream",
        "ointment",
        "gel",
        "lotion",
        "patch",
        "patches",
        "inhaler",
        "nebulizer",
        "neb",
        "nebs",
        "injection",
        "inj",
        "pen",
        "vial",
        "drop",
        "drops",
        "spray",
        "suppository",
        "powder",
        "oral",
        "po",
        "iv",
        "im",
        "sq",
        "sc",
        "subq",
        "subcutaneous",
        "sublingual",
        "sl",
        "topical",
        "transdermal",
        "inhaled",
        "nasal",
        "intranasal",
        "ophthalmic",
        "otic",
        "rectal",
        "pr",
    }
)
FREQUENCY_WORDS = frozenset(
    {
        "daily",
        "bid",
        "tid",
        "qid",
        "qd",
        "qod",
        "qhs",
        "hs",
        "qam",
        "qpm",
        "prn",
        "q",
        "h",
        "hr",
        "hrs",
        "hour",
        "hours",
        "hourly",
        "nightly",
        "weekly",
        "monthly",
        "once",
        "twice",
        "times",
        "day",
        "days",
        "week",
        "every",
        "morning",
        "evening",
        "night",
        "bedtime",
        "needed",
        "meals",
        "ac",
        "pc",
        "stat",
        "x",
    }
)
CONNECTIVE_WORDS = frozenset(
    {"a", "an", "and", "as", "at", "by", "for", "in", "of", "on", "or", "plus", "the", "to", "w", "with"}
)
SALT_WORDS = frozenset(
    {
        "hydrochloride",
        "succinate",
        "tartrate",
        "besylate",
        "maleate",
        "mesylate",
        "citrate",
        "sulfate",
        "sodium",
        "potassium",
        "calcium",
        "magnesium",
        "acetate",
        "phosphate",
        "bromide",
        "chloride",
        "fumarate",
        "hyclate",
        "monohydrate",
    }
)
CONDITION_WORDS = frozenset(
    {
        "acid",
        "afib",
        "agitation",
        "allergy",
        "allergies",
        "anxiety",
        "arthritis",
        "asthma",
        "behavior",
        "behavioral",
        "bladder",
        "blood",
        "bone",
        "bowel",
        "bowels",
        "bp",
        "breathing",
        "cardiac",
        "chf",
        "cholesterol",
        "constipation",
        "copd",
        "dementia",
        "depression",
        "diabetes",
        "diabetic",
        "dm",
        "edema",
        "eye",
        "eyes",
        "gerd",
        "gi",
        "glaucoma",
        "glucose",
        "gout",
        "heart",
        "htn",
        "hypertension",
        "insomnia",
        "kidney",
        "lipid",
        "lipids",
        "lung",
        "memory",
        "mood",
        "nausea",
        "pain",
        "parkinson",
        "parkinsons",
        "pressure",
        "prostate",
        "psych",
        "psychiatric",
        "reflux",
        "renal",
        "respiratory",
        "seizure",
        "seizures",
        "skin",
        "sleep",
        "stomach",
        "sugar",
        "sugars",
        "thyroid",
        "urinary",
        "wound",
    }
)
DRUG_CLASS = re.compile(
    r"anti(?:biotic|hypertensive|coagulant|depressant|psychotic|platelet|emetic|convulsant|epileptic|histamine|"
    r"arrhythmic|diabetic|inflammator|anxiety|cholinergic|fungal|viral|spasmod|parkinson|seizure|hyperglycemic|"
    r"lipid|gout|tussive)\w*|"
    r"diuretics?|statins?|inhalers?|steroids?|corticosteroids?|opioids?|opiates?|narcotics?|nsaids?|laxatives?|"
    r"stool|softeners?|sedatives?|hypnotics?|benzodiazepines?|benzos?|beta|blockers?|ace|inhibitors?|arbs?|ssris?|"
    r"snris?|supplements?|hypoglycemics?|stabilizers?|vitamins?|psychotropics?|neuroleptics?|bronchodilators?|"
    r"nitrates?|electrolytes?|vaccines?|pills?|prescriptions?|rx|scripts?|orders?|psychoactive|"
    r"substances?|agents?|class"
)
NOT_NAME_WORDS = UNIT_WORDS | FORM_WORDS | FREQUENCY_WORDS | CONNECTIVE_WORDS | PLACEHOLDER_WORDS
NOT_DRUG_WORDS = frozenset(word for word in GENERIC_DRUG_WORDS if " " not in word)
ALTERNATIVE_NAME = re.compile(r"[()\[\]]")


def is_named_drug(name: str, quote: str) -> bool:
    drug = folded_text(name)
    if not drug or drug in GENERIC_DRUG_WORDS:
        return False
    names = [name, *(part for part in ALTERNATIVE_NAME.split(name) if part.strip())]
    return any(_named_in(words, quote) for words in dict.fromkeys(drug_name_words(part) for part in names))


def drug_name_words(name: str) -> tuple[str, ...]:
    kept = [word for word in folded_text(name).split() if _is_name_word(word)]
    core = [word for word in kept if word not in SALT_WORDS]
    return tuple(dict.fromkeys(core or kept))


def is_condition_or_class(word: str) -> bool:
    return word in CONDITION_WORDS or DRUG_CLASS.fullmatch(word) is not None


def _named_in(words: tuple[str, ...], quote: str) -> bool:
    if not words or all(is_condition_or_class(word) for word in words):
        return False
    salts = any(word in SALT_WORDS for word in words)
    said = [word for word in folded_text(quote).split() if _is_name_word(word) and (salts or word not in SALT_WORDS)]
    size = len(words)
    return any(tuple(said[start : start + size]) == words for start in range(len(said) - size + 1))


def _is_name_word(word: str) -> bool:
    return word.isalpha() and word not in NOT_NAME_WORDS and word not in NOT_DRUG_WORDS
