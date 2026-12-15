# 0126 The note header folds to one line while the note or the findings scroll

Date: 2026-12-16

## Context

On a laptop window 639 px tall the note screen's top bar (54 px), patient header (172 px with a batch link, and
the note tools wrapped under the name) and claim bar left 344 px for the Visit note and the findings. Reviewers
on such screens scroll a few lines at a time. On 16 December the owner agreed to fold the header while a pane
scrolls.

## Decision

- **When it folds.** When the Visit note, the findings or the PDF pages inside the note scroll down more than
  24 px, and that scroller has more room left to scroll than the whole header is tall, the patient header folds
  to one line. The two panes carry `data-review-pane` (`PANE`), and only they and the PDF pages count: a comment
  box, a list or the History drawer scrolling inside a pane changes nothing.
- **What the line holds.** The patient's name (still the page's heading), age and sex, visit type, the status
  dot and the due dot, and a Show note details button. The status banner stays under it. The batch link, the
  note tools, the sample bar and the project line come back when the header unfolds. Provider, place and date
  are in the top bar, so the line does not repeat them.
- **When it unfolds.** When the note, the PDF pages and the findings are all back at the top (switching tabs
  while the note is scrolled keeps it folded), or on Show note details, which moves the focus to the patient's
  name. The next scroll folds it again.
- **No flicker.** Folding gives the pane at most the header's height, so a pane with more room than that is
  still scrolled after the fold and cannot unfold the header again under the pointer.
- **Wide screens only.** It folds only at 1,024 px and wider, where the panes scroll on their own. Narrower, the
  page scrolls as one and the header scrolls away with it.
- **Focus.** It does not fold while the focus is on one of the header's controls, so a keyboard user never loses
  the control they are on.

## Consequences

Folded, the header is 48 px, and the window measured above gives the note and the findings 468 px instead of
344. The fold lives in `useCompactHeader`, which listens for scrolls on the panes; the line is
`CompactReviewHeader` with `CompactNoteHeading`.
