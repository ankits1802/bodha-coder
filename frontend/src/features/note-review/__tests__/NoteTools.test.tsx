import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { downloadAuditPackage } from "@/lib/api/defensibility";
import { downloadWordOriginal, voidNotes } from "@/lib/api/notes";
import { downloadSource } from "@/lib/api/sources";
import type { NoteHeader } from "@/lib/api/types";
import { saveFile } from "@/lib/download";
import { headingStatus } from "../components/NoteHeading";
import { NoteTools } from "../components/NoteTools";
import type { ReviewPermissions } from "../permissions";

vi.mock("@/lib/api/notes", () => ({ downloadWordOriginal: vi.fn(), voidNotes: vi.fn(), assignNotes: vi.fn() }));
vi.mock("@/lib/api/defensibility", () => ({ downloadAuditPackage: vi.fn(), downloadDefensePacket: vi.fn() }));
vi.mock("@/lib/api/sources", () => ({ downloadSource: vi.fn() }));
vi.mock("@/lib/download", () => ({ saveFile: vi.fn() }));

const WORD = "Original Word file";
const DOCX = new Blob(["PK"], { type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document" });
const NOTHING: ReviewPermissions = {
  decide: false,
  approve: false,
  ask: false,
  flag: false,
  compliance: false,
  retry: false,
  readAgain: false,
  reopen: false,
  remind: false,
  cancelRequest: false,
  askAgain: false,
  voidNote: false,
  restore: false,
  editVisitType: false,
  setPayer: false,
  seeRemovedComments: false,
  auditPackage: false,
};

function header(wordOriginal: boolean): NoteHeader {
  return { id: "note-1", status: "ready", visit_type: "Established patient", payer: null, word_original: wordOriginal, source: null } as unknown as NoteHeader;
}

function renderTools(note: NoteHeader, permissions: ReviewPermissions = NOTHING) {
  return render(<NoteTools note={note} permissions={permissions} readAgain={null} pending={false} onReopen={null} onVisitType={vi.fn()} onReadAgain={vi.fn()} onChanged={vi.fn()} onVoided={vi.fn()} />);
}

describe("NoteTools downloads", () => {
  afterEach(() => {
    vi.mocked(saveFile).mockReset();
    vi.mocked(downloadWordOriginal).mockReset();
    vi.mocked(downloadAuditPackage).mockReset();
  });

  it("offers the original Word file only for a note that arrived as Word", () => {
    const { rerender } = renderTools(header(false));
    expect(screen.queryByRole("button", { name: WORD })).not.toBeInTheDocument();

    rerender(<NoteTools note={header(true)} permissions={NOTHING} readAgain={null} pending={false} onReopen={null} onVisitType={vi.fn()} onReadAgain={vi.fn()} onChanged={vi.fn()} onVoided={vi.fn()} />);

    expect(screen.getByRole("button", { name: WORD })).toBeInTheDocument();
  });

  it("offers the original file of a note split from it, with the note's pages", async () => {
    vi.mocked(downloadSource).mockResolvedValue({ blob: DOCX, fileName: "bodha-file-abcd1234.pdf" });
    renderTools({ ...header(false), source: { id: "file-1", pages: [2, 3] } });

    fireEvent.click(screen.getByRole("button", { name: "Original file, pages 2–3" }));

    await vi.waitFor(() => expect(saveFile).toHaveBeenCalledWith(DOCX, "bodha-file-abcd1234.pdf"));
    expect(downloadSource).toHaveBeenCalledWith("file-1");
  });

  it("saves the original under the name the server gives", async () => {
    vi.mocked(downloadWordOriginal).mockResolvedValue({ blob: DOCX, fileName: "bodha-note-abcd1234-original.docx" });
    renderTools(header(true));

    fireEvent.click(screen.getByRole("button", { name: WORD }));

    await vi.waitFor(() => expect(saveFile).toHaveBeenCalledWith(DOCX, "bodha-note-abcd1234-original.docx"));
    expect(downloadWordOriginal).toHaveBeenCalledWith("note-1");
  });

  it("says why the original could not be downloaded", async () => {
    vi.mocked(downloadWordOriginal).mockRejectedValue(new Error("This note did not arrive as a Word file"));
    renderTools(header(true));

    fireEvent.click(screen.getByRole("button", { name: WORD }));

    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(saveFile).not.toHaveBeenCalled();
  });

  it("keeps the audit package for those who may download it", async () => {
    vi.mocked(downloadAuditPackage).mockResolvedValue({ blob: DOCX, fileName: null });
    renderTools(header(false), { ...NOTHING, auditPackage: true });

    fireEvent.click(screen.getByRole("button", { name: "Audit package" }));

    await vi.waitFor(() => expect(saveFile).toHaveBeenCalledWith(DOCX, "bodha-audit-package.zip"));
    expect(downloadAuditPackage).toHaveBeenCalledWith("note-1");
  });
});

describe("NoteTools read again", () => {
  it("names the read again for what changed since the note was read", () => {
    const onReadAgain = vi.fn();
    const permissions = { ...NOTHING, readAgain: true };
    const { rerender } = render(
      <NoteTools note={header(false)} permissions={permissions} readAgain="prompt" pending={false} onReopen={null} onVisitType={vi.fn()} onReadAgain={onReadAgain} onChanged={vi.fn()} onVoided={vi.fn()} />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Read again" }));
    expect(onReadAgain).toHaveBeenCalledTimes(1);
    rerender(<NoteTools note={header(false)} permissions={permissions} readAgain="payer" pending={false} onReopen={null} onVisitType={vi.fn()} onReadAgain={onReadAgain} onChanged={vi.fn()} onVoided={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Read again with this payor" })).toBeInTheDocument();
  });
});

describe("voiding a note", () => {
  it("hands the review back once the note is voided, so it can leave the order and return to the queue", async () => {
    vi.mocked(voidNotes).mockResolvedValue({ voided: ["note-1"] } as unknown as Awaited<ReturnType<typeof voidNotes>>);
    const onVoided = vi.fn();
    render(<NoteTools note={header(false)} permissions={{ ...NOTHING, voidNote: true }} readAgain={null} pending={false} onReopen={null} onVisitType={vi.fn()} onReadAgain={vi.fn()} onChanged={vi.fn()} onVoided={onVoided} />);

    fireEvent.click(screen.getByRole("button", { name: "Void note" }));
    fireEvent.change(screen.getByRole("textbox", { name: "Reason" }), { target: { value: "Uploaded twice" } });
    fireEvent.click(screen.getByRole("button", { name: "Void" }));

    await vi.waitFor(() => expect(onVoided).toHaveBeenCalledTimes(1));
    expect(voidNotes).toHaveBeenCalledWith(["note-1"], "Uploaded twice");
  });
});

describe("a settled note", () => {
  it("offers Reopen among the note's tools, where a banner would only repeat the status", () => {
    const onReopen = vi.fn();
    render(<NoteTools note={header(false)} permissions={NOTHING} readAgain={null} pending={false} onReopen={onReopen} onVisitType={vi.fn()} onReadAgain={vi.fn()} onChanged={vi.fn()} onVoided={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Reopen" }));
    expect(onReopen).toHaveBeenCalledTimes(1);
  });

  it("shows billed too high in the header in the bad tone, as the queue and Today do", () => {
    const note = { ...header(false), lane: "coder", lane_reason: "code_changes", headline: "Billed too high", project: null } as NoteHeader;
    expect(headingStatus(note, "lower")).toEqual({ tone: "bad", label: "Billed too high" });
    expect(headingStatus({ ...note, status: "approved" } as NoteHeader, "lower")).toEqual({ tone: "ok", label: "Approved" });
  });
});
