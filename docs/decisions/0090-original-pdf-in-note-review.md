# 0090 The original PDF in note review, with the highlights drawn over it

Date: 2026-12-05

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
  bearer URL to PHI for its whole lifetime.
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
- **Content Security Policy.** `worker-src 'self' blob:` is added (pdf.js wraps a worker in a blob only when
  it comes from another origin, which never happens here). No `'wasm-unsafe-eval'`: documents open with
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
  exactly when it would match the same text in the Text view, never approximately.
- **Highlights on the page.** Translucent boxes with the tone's underline (`hl-ok` solid, `hl-warn`
  dashed, `hl-bad` dotted). The first box of a highlight is its button (`role="button"`, Tab, Enter or
  Space, named by the quoted words) and calls the same `onMark(keys, element)` as `HighlightedText`, so
  `FindingPeek` opens beside it; a later line of the same highlight opens it at the first box. The focused
  quote and keyboard focus are ringed in ink, because the page is white in both themes. A quote focused
  from the findings list is marked and scrolled to the middle.
- **What cannot be placed.** Quotes the note text holds but the PDF's text does not are counted below the
  toolbar ("2 quotes could not be placed on the PDF"), each a text button that opens the Text view at that
  quote for this visit. A PDF without any text is a scan: "This PDF is a scan, so highlights show in Text
  view", and the findings work as before.
- **The viewer.** Zoom out, the zoom percent (100% is 96 CSS pixels per inch), zoom in (25% to 400%), Fit
  width (the default), "Page 3 of 5" for the page crossing the middle of the view, and Open in new tab (the
  existing signed link). Pages are laid out at once from their sizes, drawn when within one view of what is
  visible (IntersectionObserver) at the device pixel ratio up to 16 million pixels a page, and cleared when
  far away. The document is destroyed when the view closes or the PDF changes. The pages scroll inside the
  panel in a focusable region named PDF pages; addenda follow below the PDF as the Text view draws them.
  The panel keeps the full width.

## Follows

- [0029](0029-nonce-content-security-policy.md)'s production policy gains `worker-src 'self' blob:` after
  `script-src`, and the proxy now also answers the `/pdfjs/` files, which are not pages.
- Every PDF view writes `opened PDF` to the access log, beside `opened note`.
- Character positions inside a run are even shares of its width, so a quote that starts inside a run of
  a proportional font can be off by a fraction of a word. pdf.js splits runs at spaces and font changes,
  which keeps this small.
- pdf.js decides where spaces fall from the gaps between glyphs. Where it sees none and the note text has
  one, or where a running header or footer sits between the two halves of a quote, the quote is listed as
  not placed rather than matched loosely.
- The PDF view has no text layer, search or selection; the Text view has the text.
- CloudFront caches only `/_next/static`, so the pdf.js files come from the web server once per browser
  and version.
- `pdfjs-dist` brings `@napi-rs/canvas` as an optional dependency for Node.js; the browser build never
  loads it.
- Tests: `components/shared/pdf-view/__tests__` (the mapping with hand-computed boxes, zoom, the document
  hook, the mark layer), `features/note-review/__tests__/NotePdfView.test.tsx` and `NotePanelPdf.test.tsx`
  (the view with a fake adapter), `lib/__tests__/highlight.test.ts` (`markedRanges`),
  `lib/__tests__/contentSecurityPolicy.test.ts`, `__tests__/proxy.test.ts` and
  `backend/tests/api/test_note_pdf_file.py`.
