# 0174 A practice edits the preset of a specialty, and its rules enter the bulk audits of that specialty

Date: 2026-12-23

## Context

Each of the 67 specialties has a preset of codes and rules ([0171](0171-specialties-and-their-presets.md)). The owner asked
that a practice can use a preset, edit it or write its own, for the whole practice or for one provider. A physician has
not verified the presets yet.

## Decision

- **Off until verified.** `SPECIALTY_PRESETS` names the practices that have them, or `all`. Empty, the default, hides
  the screen and changes no reading and no audit.
- **Append-only lists.** Each save of `specialty_lists` (migration 0081) is a new revision holding the whole list. The
  provider's own list wins, then the practice's, then the shipped preset. Restoring is a revision too. A save made from
  an older revision is refused.
- **Rules enter an audit when it starts.** A bulk audit has one provider, so the rules of that provider's specialty are
  copied into it as approved rules, beside the practice's own ([0130](0130-practice-rules.md)). They are not weighed
  again for each note. A saved list, a restored preset or a provider's new specialty updates the open audits; a rule can
  be unchecked for one audit, and stays unchecked.
- **Codes are the listed codes.** They join the common codes of Setup when a note of that provider is read, so a service
  the note proves and nobody billed can be suggested.
- **A new rule is drafted by the model**, as a practice rule is, so that yes always means a problem. The person sees the
  question before saving.
- **Sources stay with their rule.** An edited rule keeps the source it came from.

## Consequences

- Rules of a specialty act only in bulk audits. The regular queue asks none of them.
- Each rule is one more question for every note of an audit; the largest preset offers 30.
- A provider whose specialty is not in the list gets no preset.
- A code that ended leaves every list on that day; the rules of open audits follow at the next save.
