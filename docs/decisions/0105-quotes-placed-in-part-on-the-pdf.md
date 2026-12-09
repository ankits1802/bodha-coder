# 0105 Quotes placed in part on the PDF

Date: 2026-12-09

Context: the PDF view ([0090](0090-original-pdf-in-note-review.md)) draws a quote only where its folded words
appear whole and in order in the text pdf.js reports, and lists the rest under the toolbar. In a call a physician
saw "5 quotes could not be placed on the PDF". Overlap was not the cause: a quote counts as placed when any of
its own matches yields a box. The quotes failed because the PDF's text runs in a different order from the text
Bodha read: two columns or a table read across, a running header or footer or a page break inside a sentence,
a line-end hyphen pdf.js keeps without its line break, a word split into runs with a space between. 0090 chose to
list such quotes rather than match loosely; this amends that choice.

## Choice

- **Parts, not loose matches.** When a quote the note text holds (the `sources`, as before) has no whole match
  on the PDF that draws a box, the view looks for its parts: maximal runs of the quote's consecutive words that
  also appear consecutively in the PDF's text. Words are compared after the whole matcher's own fold (NFKC, case,
  punctuation and whitespace, a hyphen before a line break joined), word for word, so a part never joins two
  words across a missing space and never matches the inside of a word. `foldedWords(text)` in `lib/highlight.ts`
  gives the folded words with their source offsets, so there is still one fold.
- **Thresholds.** A part has at least 4 words (`MIN_PART_WORDS` in `pdf-view/quoteParts.ts`), and the parts
  chosen for a quote together cover at least two fifths of its words (`MIN_PART_SHARE`, 0.4), or none is drawn.
  Numbers fold into words as for whole matches ("150/90" is two). So a quote of four words or fewer is placed
  whole or not at all, a 10-word quote needs a 4-word part, and a 30-word sentence that a two-column page reads
  across line by line is placed as its 6-word lines. Rejected: requiring one part of 40% by itself, which leaves
  that common case unplaced (each line is under 40% of a long sentence); and any single 4-word run, which would
  draw four coincidental words of a long quote.
- **Several parts.** The longest run is chosen first, then the longest run of the quote's words still free, and so
  on while one of at least 4 words is left; parts never share a word of the quote. Each chosen part is drawn
  wherever it occurs on the PDF, as a whole quote is drawn at every match. The choice is greedy, not an optimal
  cover: runs are exact and rarely compete for the same words.
- **A part never displaces a whole match.** Whole highlights are resolved first, as before (`markedRangesFrom`:
  the focused quote first, then by start, keys merged). A part that overlaps a kept highlight is not drawn; its
  findings join that highlight's keys, and a focused part makes it focused. Parts that overlap each other are
  kept focused first, then by start, and a dropped one's findings join the kept one. Every finding behind a word
  is still reached by clicking it.
- **How a part looks.** The tone's tint and underline (`hl-ok` solid, `hl-warn` dashed, `hl-bad` dotted) plus a
  1.5 px dashed line in the tone's colour (`--color-ok`, `--color-warn`, `--color-bad`, which have light and dark
  values) along its top edge. The request was a dashed underline instead of the solid one; warn already has a
  dashed underline and bad a dotted one, so a part of a warn quote would look exactly like a whole one and a part
  of an ok quote like a whole warn quote but for colour. The top line keeps each tone's own underline, so tone is
  never colour alone, and adds a shape no whole highlight has; the page is white in both themes, as for the
  underline. The part's button is named by its words and ", part of the quote"; a click, Enter or Space opens
  the same card as a whole highlight, a later line opens beside itself, and a focused part rings in ink.
- **The list.** Only a quote with no part that draws stays under "could not be placed"; the heading adds "and 3
  were placed in part" when some were (one full sentence per case in `note-pdf/strings.ts`). When every quote is
  placed whole or in part there is no row.
- **Speed.** The matching is kept per page-text array (a `WeakMap` on the `PageText[]` that `usePdfDocument`
  holds while the PDF is open, `pdf-view/pdfQuotes.ts`) and per quote: the layout, the whole-match finder (one
  fold of the PDF's text), the word index (one more pass), and for each quote its whole spans, whether one draws
  and its parts. The note text's finders are kept per sources array the same way. A change of focus, filter,
  tone or findings re-resolves the highlights from these without folding the PDF again. Costs, for L characters
  and W words of PDF text and a quote of q words: the index is O(L) once; a quote without a whole match costs
  O(q + its words' occurrences in the PDF) to find its maximal runs, because a run is followed only from its
  first word so each pair of a quote word and a PDF word is looked at once, then O(k × R × q) to choose k parts
  from the R runs of 4 words or more. Nothing compares a quote with every PDF word except a quote whose words
  all repeat throughout the PDF, bounded then by q × W (60 × 25,000 for a long quote on a 50-page PDF, done once).
  Drawing a highlight now finds its first text run by binary search instead of scanning every run of the PDF for
  each highlight (a scanned 50-page PDF has about 50,000 runs, one per word and one per gap). Resolving overlaps
  stays quadratic in the number of highlights, not pages.

## Follows

- 0090's "a quote matches the PDF exactly when it would match the same text in the Text view, never
  approximately" now covers whole matches only; failing one, a quote's parts are drawn and shown as parts. Of its
  Follows: a header or footer between two halves of a quote now leaves both halves drawn in part; a missing space
  still ends a part there.
- A word that differs between the PDF and the note text (an OCR misreading, a hyphen pdf.js keeps without its
  line break, a word split by a space) ends a part at that word; the words either side are placed if long
  enough. Scanned pages ([0096](0096-highlights-on-scanned-pdfs.md)) work the same way, over the words Textract
  read.
- `placeMarks(pages, marks, sources, measure?)` takes the sources; `unplacedQuotes` is replaced by
  `quotePlacement(pages, marks, sources)` (`unplaced`, `partial`); `MarkBox` has `part`. The layout and box
  geometry moved from `pdfMarks.ts` to `pdfBoxes.ts`.
- Tests: `components/shared/pdf-view/__tests__/quoteParts.test.ts` (the thresholds, longest first, both halves,
  every place, no join across a missing space, the fold and a line-end hyphen), `pdfMarks.test.ts` (two columns
  read across, a page break with a footer and a header, two shared words stay unplaced, only quotes the note text
  holds, a whole match is never displaced, focus, nothing kept but the matching), `scanText.test.ts` (scanned
  words in two columns), `PdfMarkLayer.test.tsx` (the top line and the name),
  `note-pdf/__tests__/UnplacedQuotes.test.tsx` and `NotePdfParts.test.tsx` (the view with a fake adapter), and
  `lib/__tests__/highlight.test.ts` (`foldedWords`, `markedRangesFrom`). The whole-match tests are unchanged
  apart from passing no sources.

## Amended after review

- **A part is drawn where it belongs, not at every place it occurs.** Each chosen part was drawn wherever its
  words occur, so a part such as "patient denies chest pain shortness of breath" of a quote from the history
  also lit up in the review of systems. Now the quote's longest part (the first chosen) is still drawn at every
  place it occurs, as a whole quote is, and every other part that occurs more than once is drawn only at the
  place nearest an occurrence of the longest part, by the number of words between them (the earlier place on a
  tie). A part that occurs once is drawn as before; whole quotes are unchanged.
- Tests: `components/shared/pdf-view/__tests__/quoteParts.test.ts` (the longest part at every place, another
  part only where it is nearest, looking before and after the longest part).
