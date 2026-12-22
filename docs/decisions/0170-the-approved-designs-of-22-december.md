# 0170 The approved designs of 22 December

Date: 2026-12-22

Amends [0120](0120-note-review-14-dec.md), [0106](0106-whats-missing-for-the-provider.md) and
[0104](0104-note-review-in-four-tabs.md).

## Context

The owner asked for screens that work on a phone, a tablet and a computer, for headings in title case without articles,
for a To Fix that shows only what is missing and for a provider's questions to be easier to answer, and approved a
canvas of them on 22 December.

## Decision

- **Shape.** Buttons, fields and tabs have 10 px corners inside the app; the landing page and a phone's main button keep
  the pill. A control is at least 44 px on a touch screen. The purple of the primary button and of note review's major
  headings is unchanged.
- **Headings** are in title case without a, an or the. Buttons, labels and messages stay in sentence case.
- **To Fix** is one list, Missing From Note. What the note meets, a met medical necessity and the list of MEAT are not
  shown there; they stay on CDI. This reverses 0120, which kept them in both places for teaching. The visit code card
  shows only when it asks for something. Message shows the request as the provider will read it.
- **Note review below 1,024 px** shows the note or the findings, one at a time.
- **The provider's questions are open** when the page opens. 0106 folded them; a provider comes to answer them.
- **The queue** opens a note from anywhere on its row, selects runs with Shift, moves by keyboard, keeps its rows in
  place while it loads and gathers its filters in a sheet on phones.
- **Today** puts the lists of work first and refreshes while notes are being read.
- **Keys.** 1 to 4 open note review's tabs, and A confirms for compliance as it approves for a coder.

## Consequences

- A coder who used To Fix to teach from met conditions finds them on CDI.
- Tab content no longer animates in, so a tab reached by a key shows at once.
- A confirmation by compliance has no Undo, by key as by button.
