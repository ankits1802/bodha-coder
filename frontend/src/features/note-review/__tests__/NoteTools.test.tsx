import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { downloadAuditPackage } from "@/lib/api/defensibility";
import { downloadWordOriginal } from "@/lib/api/notes";
import type { NoteHeader } from "@/lib/api/types";
import { saveFile } from "@/lib/download";
import { NoteTools } from "../components/NoteTools";
import type { ReviewPermissions } from "../permissions";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn() }) }));
vi.mock("@/lib/api/notes", () => ({ downloadWordOriginal: vi.fn(), voidNotes: vi.fn(), assignNotes: vi.fn() }));
vi.mock("@/lib/api/defensibility", () => ({ downloadAuditPackage: vi.fn(), downloadDefensePacket: vi.fn() }));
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
  return { id: "note-1", status: "ready", visit_type: "Established patient", payer: null, word_original: wordOriginal } as unknown as NoteHeader;
}

function renderTools(note: NoteHeader, permissions: ReviewPermissions = NOTHING) {
  return render(<NoteTools note={note} permissions={permissions} readAgain={null} readAgainPending={false} onVisitType={vi.fn()} onReadAgain={vi.fn()} onChanged={vi.fn()} />);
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

    rerender(<NoteTools note={header(true)} permissions={NOTHING} readAgain={null} readAgainPending={false} onVisitType={vi.fn()} onReadAgain={vi.fn()} onChanged={vi.fn()} />);

    expect(screen.getByRole("button", { name: WORD })).toBeInTheDocument();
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
      <NoteTools note={header(false)} permissions={permissions} readAgain="prompt" readAgainPending={false} onVisitType={vi.fn()} onReadAgain={onReadAgain} onChanged={vi.fn()} />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Read again" }));
    expect(onReadAgain).toHaveBeenCalledTimes(1);
    rerender(<NoteTools note={header(false)} permissions={permissions} readAgain="payer" readAgainPending={false} onVisitType={vi.fn()} onReadAgain={onReadAgain} onChanged={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Read again with this payor" })).toBeInTheDocument();
  });
});
