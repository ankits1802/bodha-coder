# 0100 Signs a note was drafted in an outside AI tool

Date: 2026-12-06

Context: at the 5 December meeting (item 30) the team looked at a provider's notes that had been produced by
pasting data from the facility EHR (PointClickCare) into ChatGPT and printing the answer. Patient data sent to a
tool with no business associate agreement is a privacy matter the practice's compliance officer wants to know
about. The signs named were faint text at the top of the page (the browser's print header carrying the chat
page's title or address), em dashes in nearly every line, and wording that matches a shared template. Shared
wording is already found by the copied-text index ([0083](0083-copied-text-across-notes.md)); this records a
check for the rest. It is deterministic: no model is called.

## The check

`services.outside_ai.read_draft_signs(pages, metadata)` reads the note's PDF one page at a time as pypdf extracts
it (`adapters.pdf_text.read_pdf_pages`: each page's text, and the document's Title, Producer and Creator). A
scanned PDF without a text layer is read as one page of the document text the model extracted, so its header and
footer are that text's first and last lines.

- **Chatbots, in one constant.** `CHATBOTS` lists each tool with its addresses (chatgpt.com, chat.openai.com,
  gemini.google.com, bard.google.com, aistudio.google.com, claude.ai, copilot.microsoft.com,
  copilot.cloud.microsoft, perplexity.ai, chat.deepseek.com, grok.com, chat.mistral.ai, meta.ai, poe.com,
  huggingface.co/chat), the names that identify it anywhere in a header line or metadata ("ChatGPT",
  "Google Gemini", "Google Bard", "Microsoft Copilot", "DeepSeek", "Meta AI", "HuggingChat"), and the names that
  identify it only as a browser page title (Gemini, Claude, Copilot, Perplexity, Grok, Le Chat and the rest): the
  whole title, or its last part after " - ", " | " or a dash, as in "Visit note - Claude". Names that are also
  first names, surnames or words (Claude, Poe, Perplexity, Copilot, Grok) therefore never count inside running
  text such as "Electronically signed by Claude Monet, MD". An address after "@" (an email domain) does not count.
- **Header and footer lines.** The first and last two non-blank lines of each page (`EDGE_LINES`), and, anywhere
  on the page, a line shaped like a browser print header or footer: starting with a date and time
  ("12/5/25, 3:41 PM") or ending with an address and a page counter ("https://chatgpt.com/c/... 1/3",
  "... 2 of 3"), since pypdf can put those lines anywhere in a page's text.
- **Strong signs.** A header or footer line naming a chatbot (`header_footer`), or a PDF Title, Producer or Creator
  naming one (`pdf_metadata`; the Title is read as a page title). One strong sign raises the finding.
- **Weak signs.** Lines are the non-blank lines of every page; a text line has at least 3 words
  (`TEXT_LINE_WORDS`).
  - `em_dashes`: at least 5 text lines with an em dash (U+2014, `EM_DASH_LINES`) and at least 30% of the text
    lines (`EM_DASH_SHARE`). "Nearly every line" is lower once a PDF wraps sentences over two or three lines.
  - `markdown`: at least 2 lines (`MARKDOWN_LINES`) with markdown left in: `**bold**`, a `#` to `######`
    heading, a `---`, `***` or `___` rule on its own line, a table rule such as `|---|---|`, or a pipe row
    (`| a | b |`) in a note that has a table rule. Pipe rows alone do not count: plain-text EHR printouts, and
    Word notes set into a PDF ([0068](0068-word-notes.md)), draw tables with pipes.
  - `boilerplate`: at least 1 line (`BOILERPLATE_LINES`) of chatbot wording: a line starting "Certainly" or
    "Absolutely", "Sure!" or "Of course!", "Here is a/an/the/your" or "Here's a/an/the/your"; or "I hope this
    helps", "As an AI", "Let me know if you('d / would) like" or "Would you like me to" anywhere.
  - Two kinds of weak sign together (`WEAK_SIGNALS_NEEDED`) raise the finding. Em dashes alone never do, nor
    markdown alone (a note typed in a markdown editor) nor one polite phrase.
- The thresholds are named constants in `services/outside_ai.py`, first estimates to tune against what practices
  report.

## The finding

- One `audit_risk` per note, key `outside_ai`, action `info`, default choice keep, title "Signs this note was
  drafted in an outside AI tool" (no patient data), reasoning "A note drafted in a public AI tool may mean patient
  details were shared with a service that has no business associate agreement. Compliance may want to ask the
  provider how this note was written." High with a strong sign, Medium on weak signs alone; never Critical.
- Evidence: the lines that raised it, up to 3 per sign, header and footer lines first, so note review marks them
  in the warn highlight as it does other pattern risks. Metadata is not note text; the detail names its fields.
- Detail: `source: outside_ai`, `signals` (those met, strong first), `counts` (lines found for each of the five,
  met or not), `text_lines`, `chatbots` (names found), `metadata_fields`, `text_revision`.
- **A pattern risk like copied text and repeat visits.** `OUTSIDE_AI_SOURCE` joins `finding.PATTERN_SOURCES`, so
  `is_pattern_risk` holds the note from auto-approval and from round sampling and a coder opens it. It is added
  only when the read asked for the audit section (`pattern_findings.audits_patterns`), following the practice's
  audit switch as the others do ([0091](0091-repeat-visit-windows.md), [0094](0094-owner-calls-of-6-december.md)).
- **Not sent to compliance by itself.** The finding is about how the note was written, not about what was billed,
  and the claim may be right. Holding every such note in the compliance lane would stop billing on a workflow
  question that compliance settles with the provider, not note by note. Compliance sees the count per provider
  and the notes on its page and in the morning email; a coder can still flag a note.
- **When it runs.** On every read, after the note is indexed (`pattern_findings.outside_ai_findings`, with the PDF
  bytes the read already fetched and the latest document text). A billed-code edit copies it from the reading it
  replaces (`kept_outside_ai`), since neither the PDF nor its text changed; a repeat-visit derivation already
  copies every other finding. Reading the note again checks it afresh.

## Where it shows

- **Note review**: an audit risk labelled **Outside AI tool** above its title, its lines in the warn highlight.
- **Compliance → Copied text** (the same Month): a provider is listed when they have a copied-text pattern or a
  note in the month whose current reading carries the finding (voided notes left out). The row adds an orange
  "2 outside AI notes" dot and unfolds those notes (patient, Seen date, status, each a link) below the patterns.
  `GET /api/compliance/copied-text` answers `outside_ai_notes` per provider; its `listed copied text` access entry
  counts them.
- **Morning email**: "Notes with signs of an outside AI tool in the last day", for admins and compliance, after
  the copied-text patterns, linking to Compliance. `services.outside_ai_report.count_new_outside_ai` counts the
  notes whose current reading finished in the last day and carries the finding when no earlier reading did, so a
  billed-code edit does not count a note twice.

## What follows

- A chat page printed on paper and then scanned keeps its header only if the model's extracted text keeps it.
- An AI scribe the practice uses under a business associate agreement is not on the list and raises nothing
  unless its notes carry markdown and chatbot wording together; a tool on the list raises the finding wherever
  its name or address is printed, and the coder keeps the note.
- New chat tools appear often; one is added to `CHATBOTS` with a test that its address is known, and nothing
  else changes.
- The read parses the PDF once more with pypdf (milliseconds for a few pages).
- A provider with outside AI notes and no copied-text pattern is listed under Copied text, the panel keeping its
  title; a panel of its own was not worth a second Month menu on the page.
- Amends [0084](0084-morning-email-names-what-needs-help.md) (one more item in the morning email) and
  [0091](0091-repeat-visit-windows.md) (a third pattern source).

## Amended after review

A review ran ordinary notes through the check and found false signs; these rules replace the ones above where
they differ.

- **Names.** A chatbot's product words (ChatGPT, Google Gemini, Meta AI and the rest) count only on a print line
  (a line starting with a date and time, or ending with an address and a page counter) or in the PDF metadata,
  and match with their capitals, so "bone meta AI therapy" and a patient "asking ChatGPT about his diet" in the
  last line raise nothing. Web addresses still count on any header or footer line.
- **Page titles.** A title naming a chatbot counts in the PDF Title, on a date-and-time line of a page that also
  carries a browser footer (address and page counter), or as a header or footer line that is the name alone. A
  separator counts only with spaces around it, so "DUPONT, JEAN-CLAUDE" and an EHR stamp "Signed - Claude" on a
  page without a browser footer raise nothing.
- **Markdown.** A single `#` heading is not markup (problem lists use it); `##` and deeper are.
- **Chatbot wording.** "Certainly", "Absolutely", "Sure" and "Of course" count only capitalised at the start of a
  line and followed by "!" or ","; "let me know if you would like" and "would you like me to" count only beside
  another chatbot phrase, so a consult letter's closing line is not a sign.

## Amended 2026-12-16

The signs are no longer read with patterns or from the PDF metadata: the audit part of the read judges `outsideAiTool` and the finding needs its quote in the note ([0135](0135-gemini-reads-upload-fields.md)).
