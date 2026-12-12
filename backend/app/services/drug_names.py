from __future__ import annotations

from app.core.quotes import folded_text

__all__ = ["GENERIC_DRUG_WORDS", "drug_name_words", "is_named_drug"]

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
NOT_NAME_WORDS = UNIT_WORDS | FORM_WORDS | FREQUENCY_WORDS | CONNECTIVE_WORDS | PLACEHOLDER_WORDS
NOT_DRUG_WORDS = frozenset(word for word in GENERIC_DRUG_WORDS if " " not in word)


def is_named_drug(name: str, quote: str) -> bool:
    drug = folded_text(name)
    if not drug or drug in GENERIC_DRUG_WORDS:
        return False
    words = drug_name_words(name)
    said = set(folded_text(quote).split())
    return bool(words) and all(word in said for word in words)


def drug_name_words(name: str) -> tuple[str, ...]:
    kept = [word for word in folded_text(name).split() if _is_name_word(word)]
    core = [word for word in kept if word not in SALT_WORDS]
    return tuple(dict.fromkeys(core or kept))


def _is_name_word(word: str) -> bool:
    return word.isalpha() and word not in NOT_NAME_WORDS and word not in NOT_DRUG_WORDS
