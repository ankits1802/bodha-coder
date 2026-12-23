# 0178 A visit level choice holds until the note is read again

Date: 2026-12-23

Amends [0004](0004-routing.md), [0020](0020-measured-accuracy-and-earned-autonomy.md),
[0080](0080-coding-rule-fixes.md), [0088](0088-colour-groups-sampling-and-provider-level-steps.md),
[0121](0121-billed-code-from-the-note-and-documentation-measures.md) and
[0161](0161-choices-approvals-and-clearances-follow-the-reading.md).

## Context

A visit level is chosen by the coder, compliance, the provider or a review round. The claim must carry the choice of the
person who decided last, and an automatic step must not replace it.

## Decision

- **Confirm is a choice.** Compliance's **Confirm** records `accept` on the visit, so the claim bills the code the button
  names, whatever was chosen before.
- **A reopened note waits for a person.** Bodha does not approve a note by itself when a claim or an audit verdict was
  already recorded on the same reading, whoever approved it. A billed-code edit or a repeat-visit refresh is the same
  reading (`analyses.response_key`); a new reading may be approved again.
- **Compliance measures from the upload.** Two or more levels are counted from the visit code as received as well as from
  the code billed now. A billed-code edit cannot take a note out of Compliance. A cleared note stays cleared.
- **A changed family takes the higher level.** When the visit type or a telehealth setting moves a visit read by time to
  another family, its code is the higher of the code by time and the code by decision making. The verified evidence
  still caps it.
- **A round respects Keep.** A round approved at the higher level leaves out a note whose coder chose **Keep**.
- **The provider's Keep restores the code.** The visit code as received comes back as a new billed revision with reason
  `provider`, and the findings are made again from the stored reading. Other edited codes stay.
- **A sample counts by the coder's last choice.** A sample marked right whose coder then departs from Bodha counts as not
  right. The stored result is written once and stays; `round_members.departed_samples` derives the rest from the
  decisions. A sample can be marked only while its note is open for review on the reading that was drawn.
- **A better-paid family needs a reason.** Accepting a visit code of another family that pays more takes an override
  reason. "Pays more" compares the facility or non-facility amounts of the note's place of service.
  A round approved at the higher level leaves such a note to its coder.

## Consequences

- Some notes that Bodha approved again at once after a reopen now wait in the queue.
- A round can end after its sample passed, when a coder changes a sampled note.
- Past rounds in **Insights** count a sample whose coder departed as not right.
