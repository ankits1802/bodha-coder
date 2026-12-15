# 0126 The note header folds to one line while the note or the findings scroll

Date: 2026-12-16

## Context

On a laptop window 639 px tall the note screen's top bar (54 px), patient header (172 px with a batch link, and
the note tools wrapped under the name) and claim bar left 344 px for the Visit note and the findings. Reviewers
on such screens scroll a few lines at a time. On 16 December the owner agreed to fold the header while a pane
scrolls.

## Decision

- **When it folds.** When the Visit note, the findings or a scroller inside them (the PDF pages) scrolls down
  more than 24 px and still has more than 240 px left to scroll, the patient header folds to one line.
- **What the line holds.** The patient's name (still the page's heading), age and sex, visit type, the status
  dot and the due dot, and a Show note details button. The status banner stays under it. The batch link, the
  note tools, the sample bar and the project line come back when the header unfolds. Provider, place and date
  are in the top bar, so the line does not repeat them.
- **When it unfolds.** When the pane that was scrolled is back at the top, or on Show note details, which moves
  the focus to the patient's name.
- **No flicker.** The 240 px of room means a pane that would stop scrolling once the header folds never folds
  it, so the header cannot jump between the two forms. A scroller that does not scroll down (a table scrolled
  sideways) changes nothing.
- **Wide screens only.** It folds only at 1,024 px and wider, where the panes scroll on their own. Narrower, the
  page scrolls as one and the header scrolls away with it.
- **Focus.** It does not fold while the focus is in the header, so a keyboard user never loses the control they
  are on.

## Consequences

Folded, the header is 48 px, and the window measured above gives the note and the findings 468 px instead of
344. The fold lives in `useCompactHeader`, which listens for scrolls on the panes; the line is
`CompactReviewHeader` with `CompactNoteHeading`.
