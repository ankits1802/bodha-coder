# 0175 A Word file keeps its page starts, and the inbox tells of files waiting to be split

Date: 2026-12-23

## Context

A file with several notes is split by its pages ([0173](0173-files-that-hold-several-notes.md)). The PDF made from a Word
file ran its text together, so two notes on two Word pages could share a page and could not be split. A file that came by
email, folder or EHR waited on Upload notes with nobody told.

## Decision

- **Page starts are kept.** The PDF made from a Word file starts a page where the Word file has a page break, a paragraph
  set to start a page, or a section that starts on a new page. Breaks that would leave an empty page are dropped. A page
  that is only full, with no break in the file, still depends on Word's layout and is not known.
- **One unread item.** When such a file is ready to split, or could not be read, each admin and coder without an unread
  item of this kind gets one (`files_to_split`, migration 0082). It opens Upload notes, names no file and holds no
  patient detail. A file someone uploaded by hand tells nobody, as that person is looking at it.

## Consequences

- A Word file with page breaks that was uploaded before this change gives another PDF now, so sending it again is not
  seen as a duplicate.
