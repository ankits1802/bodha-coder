import { describe, expect, it } from "vitest";
import { NOTE_FILE_ACCEPT, isNoteFile } from "../noteFiles";

const WORD_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";

describe("isNoteFile", () => {
  it("takes PDF and Word .docx notes by type or by name", () => {
    expect(isNoteFile(new File(["%PDF-1.7"], "visit.pdf", { type: "application/pdf" }))).toBe(true);
    expect(isNoteFile(new File(["%PDF-1.7"], "VISIT.PDF", { type: "" }))).toBe(true);
    expect(isNoteFile(new File(["PK"], "visit.docx", { type: WORD_TYPE }))).toBe(true);
    expect(isNoteFile(new File(["PK"], "Visit.DOCX", { type: "" }))).toBe(true);
    expect(isNoteFile(new File(["PK"], "scan", { type: WORD_TYPE }))).toBe(true);
  });

  it("leaves out older Word files, macro-enabled Word files and anything else", () => {
    expect(isNoteFile(new File(["ÐÏ"], "visit.doc", { type: "application/msword" }))).toBe(false);
    expect(isNoteFile(new File(["PK"], "visit.docm", { type: "application/vnd.ms-word.document.macroEnabled.12" }))).toBe(false);
    expect(isNoteFile(new File(["note"], "visit.txt", { type: "text/plain" }))).toBe(false);
    expect(isNoteFile(new File(["png"], "logo.png", { type: "image/png" }))).toBe(false);
  });
});

describe("NOTE_FILE_ACCEPT", () => {
  it("lets the file picker offer PDF and Word .docx files only", () => {
    expect(NOTE_FILE_ACCEPT.split(",")).toEqual(["application/pdf", WORD_TYPE, ".pdf", ".docx"]);
  });
});
