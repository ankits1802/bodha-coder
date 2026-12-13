# 0115 One build for each repeated piece of a screen

Date: 2026-12-13

## Context

The design review of 13 December ([design-review-2026-12-13.md](../design-review-2026-12-13.md)) read the CI
sweep's 192 pictures of every screen for every role. Most faults were one piece drawn several ways: folded rows
with three chevrons, empty lists in four forms, section headings in four sizes, a header action on the title line
or the subtitle line, fields 2 px taller than the button beside them, a link row's › stranded on a line of its own.

## Choice

- **Fix the shared piece, not the screen.** Each repeated piece has one build in `components/ui`, and screens use
  it: `FoldChevron` for every row that opens in place, `SectionHeader` for a heading above a panel, `LinkRow` for a
  row that opens a page, `EmptyState` with a `panel` option on `RemoteView` for a page's empty list, `PageHeader`
  centring its actions on the title line.
- **Field rings drawn inside the box.** A text field's ring (`--shadow-control`, with its focus and error forms)
  is an inset shadow, so the field is as tall as it looks and matches a medium button. The outer ring tokens stay
  for groups whose children would paint over an inset ring (the sign-in field group, the two-step QR frame).
- **Stat grid rows shared by subgrid.** A stat cell spans three rows of its grid (label, figure, note) as a
  subgrid, so a label that wraps moves every figure in its row together instead of only its own.
- **A field label is never drawn twice.** When a heading right above a field already shows its word, the label is
  hidden (`Field` `labelHidden`) and stays the accessible name, so tests and assistive technology find the same
  name.
- **The pictures decide what is a fault.** The focus ring the sweep leaves on the primary action, the Inter
  fallback and sticky elements in a full-page capture are not faults; a finding that contradicts DESIGN.md or the
  canvas is kept as specified.

## Follows

- DESIGN.md lists the pieces under Shape and controls; CORE_API.md catalogues them.
- A finding left alone is recorded in the review with its reason; nothing was removed to make a screen look tidier.
