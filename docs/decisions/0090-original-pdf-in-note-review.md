# 0090 The original PDF in note review, with the highlights drawn over it

Date: 2026-12-05 (revised 2026-12-06 after a review: measured character positions, the card beside the
clicked line, quotes shown in the note that the PDF cannot place, page memory, pages that fail alone, one
download per review, the scan threshold, the keyboard ring and the policy as shipped)

Context: note review showed only the text Bodha extracted from the PDF, with each finding's quotes
highlighted ([0087](0087-wider-screens-and-quicker-setup.md)); the PDF itself opened in a new tab through a
signed link, and 0087 left "the original PDF beside the findings" for later. Coders read a note as the
provider wrote it: its layout, tables, scanned pages and signature. They want that page and the highlights
together.

## Choice

- **PDF first.** The Visit note panel has a Text / PDF segmented control in its header; PDF is the default.
  The choice is kept on the device in local storage (`bodha.noteView`, read and written inside try/catch),
  never on the server. A PDF that cannot be fetched or read shows the Text view with an alert for that
  note only; the stored choice stays and choosing PDF tries again.
- **Bytes through the API.** `GET /api/notes/{id}/document/file` (note readers, `SightedReader`, so a blind
  audit refuses it) reads `notes.file_key` through the object store adapter, so a replaced PDF serves the
  current file, and answers `application/pdf` with `Content-Disposition: inline;
  filename="bodha-note-<first 8 of the note id>.pdf"` and `Cache-Control: no-store, private`. It writes
  `opened PDF` to the access log, like the signed link. The `/api` middleware that sets `no-store` now keeps
  a route's own `Cache-Control` when that already forbids storing. Rejected: giving pdf.js the signed link.
  The bucket would need CORS for the app, `connect-src` would gain the bucket's host, and the link is a
  bearer URL to PHI for its whole lifetime. The view downloads with an abort signal, so leaving it or
  moving to another note stops the download, and the Visit note panel keeps the bytes for the note and its
  current text revision while the review screen is open (`useNotePdfFile`), so switching Text and PDF
  neither downloads the file again nor writes another `opened PDF` row; a failed download is not kept.
  `openPdf` hands pdf.js a copy, because pdf.js takes ownership of the bytes it is given.
- **The library.** `pdfjs-dist` 6.5.438 (Mozilla's pdf.js, Apache-2.0, the renderer Firefox ships), the
  latest stable release, pinned exactly. Writing a PDF renderer is out of the question, and react-pdf only
  wraps the same library in components we would restyle anyway. It sits behind
  `components/shared/pdf-view/`: `pdfjs.ts` is the only file that imports it and answers the small contract
  in `pdfFile.ts` (`OpenPdf`, `PdfFile`, `PdfPageSource`), so another renderer replaces one file. It is
  loaded by `import()` inside an effect when the PDF view opens, so never on the server and never in another
  screen's bundle: about 136 KB gzip on the page, and the worker about 378 KB gzip in its own thread.
- **Files from our own origin.** `scripts/pdf-assets.mjs`, run by `predev` and `prebuild`, copies the
  worker, the JavaScript decoders for JBIG2 and CCITT fax images and for JPEG 2000, the standard fonts and
  the CMaps from the installed package to `public/pdfjs/<version>/` (ignored by git). The adapter points
  pdf.js there, so page code and worker always come from the same release, and `next.config.ts` serves the
  versioned folder with a one-year immutable cache. No CDN. Rejected: `new Worker(new URL(...,
  import.meta.url))`. It covers the worker, but pdf.js fetches its decoders and fonts by name from a folder,
  and whether Turbopack resolves a package path in `new URL` could not be checked without a build.
- **Content Security Policy.** `worker-src 'self'` is added, without `blob:`: pdf.js wraps a worker in a
  blob only when it comes from another origin, which never happens here. No `'wasm-unsafe-eval'`: documents open with
  `useWasm: false`, so pdf.js decodes JBIG2, CCITT and JPEG 2000 with the JavaScript decoders and runs
  PostScript functions in JavaScript, and pdf.js 6 has no eval path. The worker file passes through
  `src/proxy.ts`, so the worker runs under the page's policy too. XFA, scripting and the annotation layer
  stay off, and `disableWorkerRendering` keeps drawing on the page's canvases.
- **One matcher.** `lib/highlight.markedRanges(text, marks)` is the matching that `highlightSegments`
  used (fold, all spans, overlaps merged with their keys, the focused quote wins), now exported, and
  `highlightSegments` builds on it. `pdf-view/pdfMarks.ts` joins the text runs pdf.js reports for every page
  (a line break where pdf.js reports one, another at each page end), runs `markedRanges` once over the whole
  document, so a quote that a page break splits still matches, and maps each range back to the runs'
  characters and from there to boxes in fractions of the page, one per line. A quote matches the PDF
  exactly when it would match the same text in the Text view, never approximately. The fold applies NFKC
  to each character with the combining marks that follow it, as `core/quotes.py` normalizes the whole
  text, so a ligature, a full-width digit or an accent typed in two parts matches on both sides while every
  match still maps back to the original characters.
- **Where the characters sit.** pdf.js 6 keeps the spaces of a line inside one text run, so a run is often a
  whole line. A character's position inside a run is the width of the text before it, measured with canvas
  `measureText` (an `OffscreenCanvas`) in the family pdf.js reports for the run's font (`styles[fontName]
  .fontFamily`, the family its own text layer uses), scaled so the whole run measures its reported width.
  `placeMarks` takes the measure as an argument; without one (no `OffscreenCanvas`, as in the tests) the
  positions are even shares of the run's width.
- **Highlights on the page.** Translucent boxes with the tone's underline (`hl-ok` solid, `hl-warn`
  dashed, `hl-bad` dotted). The first box of a highlight is its button (`role="button"`, Tab, Enter or
  Space, named by the quoted words) and calls the same `onMark(keys, element)` as `HighlightedText`, so
  `FindingPeek` opens beside it. A later line of the same highlight calls `onMark(keys, line, first box)`:
  the card opens beside the line that was clicked, and Escape gives focus back to the first box. A card
  whose anchor has scrolled out of view stays inside the window (`floatingStyle` keeps its top or bottom
  edge at least 8 px in). Both rings are ink, because the page is white in both themes: the focused quote
  is a solid ring just outside its box, keyboard focus a dashed ring further out, so the two never look
  alike (ink on white is 16:1). A quote focused from the findings list is marked and scrolled to the
  middle.
- **What cannot be placed.** A quote the note text holds counts as not placed when none of its matches on
  the PDF produces a box (its words are missing, or sit in runs with no width, such as vertical text).
  They are counted below the toolbar ("2 quotes could not be placed on the PDF"), the first three listed as
  text buttons that open the Text view at that quote for this visit, any more behind "Show all 5" for five
  (a toggle with `aria-expanded`, then "Show fewer"; the open list scrolls past 12 rem), so the pages stay
  near the top. Show in the note for a quote the PDF cannot place but the note text holds opens the Text
  view at it for this visit too, unless an addendum below the PDF holds it; only a request made while the
  PDF view is open counts, so choosing PDF again stays on the PDF. A PDF whose text has fewer than 100 characters is a scan (`MIN_TEXT_LAYER_CHARS`
  in `pdfMarks.ts`, the threshold `MIN_TEXT_LAYER_CHARS` in `backend/app/adapters/pdf_text.py` uses to send
  the PDF itself to the model): "This PDF is a scan, so highlights show in Text view", no boxes are drawn,
  and the findings work as before.
- **The viewer.** Zoom out, the zoom percent (100% is 96 CSS pixels per inch; plain text, not a live
  region, so Fit width does not announce every resize), zoom in (25% to 400%), Fit width (the default),
  "Page 3 of 5" for the page crossing the middle of the view, and Open in new tab (the existing signed
  link). Each page is read on its own: the pages are laid out from their sizes and drawn as soon as every
  page is known, without waiting for the text, and the highlights follow once every page's text is read. A
  page pdf.js cannot read keeps the first readable page's size, says "This page could not be shown" and
  counts as a page without text; a page whose text cannot be read is drawn without highlights; only a PDF
  with no readable page fails. Pages are drawn when within one view of what is visible
  (IntersectionObserver) at the device pixel ratio up to 16 million pixels a page; when a drawn page moves
  far away its canvas is cleared and `PdfPageSource.release()` cancels any drawing and calls pdf.js
  `page.cleanup()`, so its operator list and images are freed too. The document is destroyed when the view
  closes or the PDF changes. The pages scroll inside the panel in a focusable region named PDF pages, with
  `scrollbar-gutter: stable` so Fit width does not flicker when the scroll bar comes and goes; addenda
  follow below the PDF as the Text view draws them. The panel keeps the full width.

## Follows

- [0029](0029-nonce-content-security-policy.md)'s production policy gains `worker-src 'self'` after
  `script-src`, and the proxy now also answers the `/pdfjs/` files, which are not pages.
- Every PDF download writes `opened PDF` to the access log, beside `opened note`: once per note and text
  revision while the review screen stays open.
- The measured family is the generic one pdf.js picks for the font (serif, sans-serif or monospace), not
  the embedded font, whose glyphs pdf.js renumbers; a box can still be off by a little in an unusual font,
  but no longer drifts along a long line.
- pdf.js decides where spaces fall from the gaps between glyphs. Where it sees none and the note text has
  one, or where a running header or footer sits between the two halves of a quote, the quote is listed as
  not placed rather than matched loosely.
- The PDF view has no text layer, search or selection; the Text view has the text.
- CloudFront caches only `/_next/static`, so the pdf.js files come from the web server once per browser
  and version.
- `pdfjs-dist` brings `@napi-rs/canvas` as an optional dependency for Node.js; the browser build never
  loads it.
- Tests: `components/shared/pdf-view/__tests__` (the mapping with hand-computed boxes, also with a
  measure that gives characters different widths, the scan threshold, quotes without a box, zoom, the
  document hook with pages that fail alone and the abort, the page that lets go of its memory, the mark
  layer), `features/note-review/__tests__/NotePdfView.test.tsx`, `NotePanelPdf.test.tsx`,
  `NotePdfFocus.test.tsx` and `UnplacedQuotes.test.tsx` (the view with a fake adapter),
  `components/ui/__tests__/floating.test.ts`, `lib/__tests__/highlight.test.ts` (`markedRanges`,
  `quoteSpans`, NFKC), `lib/api/__tests__/noteDocumentFile.test.ts`,
  `lib/__tests__/contentSecurityPolicy.test.ts`, `__tests__/proxy.test.ts` and
  `backend/tests/api/test_note_pdf_file.py`.

Amended by [0105](0105-quotes-placed-in-part-on-the-pdf.md): a quote the note text holds that has no whole match
on the PDF is drawn in its parts, runs of at least four of its words that together cover at least two fifths of
it, each with the tone's tint and underline and a dashed line in the tone's colour along its top, named by its
words and ", part of the quote". Only a quote with no such part is listed as not placed, and the heading counts
the quotes placed in part. Whole matches are unchanged.

Amended by [0104](0104-note-review-in-four-tabs.md): the PDF's scrolling region is as tall as the note column on a wide screen.
