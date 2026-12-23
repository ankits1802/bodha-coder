# 0171 Specialties come from a list, and each has a preset of codes and rules

Date: 2026-12-22

## Context

A provider's specialty was free text under More, so one practice held several spellings of one specialty and few matched
a Medicare specialty. The owner asked for preset codes and rules for every major specialty, which a practice can use,
edit or leave.

## Decision

- **One catalogue.** `codes/specialties.py` holds 67 specialties with their Medicare name and what they cover. The
  provider dialog searches both. The column stays text: a specialty a practice typed before stays and can be kept.
- **A preset is a data file**, `codes/data/specialties/<key>.json`, checked whenever the tests run: every code stands in
  the shipped lists and every rule is one the service accepts.
- **What is offered.** Only rules whose source was opened and read, and only national ones. Rules of one Medicare
  contractor and rules written from memory stay in the files and are not offered.
- **Dates.** A code leaves its preset on the day it ends, and a rule leaves with its last code.
- **A rule may name any code Medicare lists**, with or without a fee, so foot care, anesthesia and drug codes can be
  named.

## Consequences

- Nothing of a preset reaches a practice yet. A physician verifies them first.
- A contractor's rules need the practice's contractor before they can be offered.

Amended 2026-12-23 by [0174](0174-a-practice-edits-the-preset-of-a-specialty.md): a practice named in `SPECIALTY_PRESETS` can use and edit the presets.
