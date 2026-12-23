import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { mayLeave } from "@/components/shared/leave-guard/leaveGuard";
import { handOffFiles } from "@/components/shared/upload-drop/droppedFiles";
import { createAuditProject } from "@/lib/api/audits";
import type { AuditProject, FilePreview, Provider } from "@/lib/api/types";
import { previewFiles, uploadNotes } from "@/lib/api/uploads";
import { ProjectForm } from "../components/ProjectForm";
import { ProjectUploadWorkspace } from "../components/ProjectUploadWorkspace";
import { EVERY_VISIT, type ProjectDraft } from "../projectDraft";
import { PROJECT_UPLOAD_TEXT } from "../projectStrings";
import type { References } from "../uploadEntries";
import { useNewProject } from "../useNewProject";
import { acceptedAll, CODE_SETS, filePreview, held } from "./uploadFixtures";

vi.mock("@/lib/api/audits", async (original) => ({ ...(await original<typeof import("@/lib/api/audits")>()), createAuditProject: vi.fn() }));
vi.mock("@/lib/api/uploads", async (original) => ({
  ...(await original<typeof import("@/lib/api/uploads")>()),
  previewFiles: vi.fn(),
  uploadNotes: vi.fn(),
}));

const DRAFT: ProjectDraft = { name: "Ortiz 2025", providerId: "prov-1", codes: EVERY_VISIT, otherCodes: "", start: "2025-01-01", end: "2025-12-31" };
const REFERENCES: References = {
  providers: [{ id: "prov-1", name: "Elena Varga", credential: "MD", place_code: "11", payer: null, active: true } as Provider],
  places: [{ code: "11", name: "Office" }],
  payers: [],
  codeSets: CODE_SETS,
};
const GAP = "Visit levels before 1 Jan 2023 follow the older E/M rules";

function fileIn(path: string): File {
  const name = path.split("/").at(-1) ?? path;
  const file = new File([`%PDF ${path}`], name, { type: name.endsWith(".pdf") ? "application/pdf" : "text/plain" });
  Object.defineProperty(file, "webkitRelativePath", { value: path });
  return file;
}

function preview(file: File): FilePreview {
  const base = filePreview({ file_name: file.name, cpt: "99310", duplicate: file.name === "held.pdf", provider_id: "prov-1", service_date: "2025-03-14" });
  if (file.name === "rescan.pdf") return { ...base, same_visits: [{ note_id: "note-9", provider_id: "prov-1", service_date: "2025-03-14", file_name: "visit.pdf" }] };
  if (file.name === "old.pdf") return { ...base, service_date: "2022-03-14", code_set_gap: GAP };
  return base;
}

function NewProjectHarness({ onDone }: { onDone: (projectId: string) => void }) {
  const project = useNewProject(DRAFT);
  return (
    <ProjectUploadWorkspace
      references={REFERENCES}
      maxFileMb={40}
      scope={{ id: project.id, providerId: DRAFT.providerId }}
      codes={null}
      startLabel={PROJECT_UPLOAD_TEXT.start.create}
      prepare={project.prepare}
      onDone={onDone}
    >
      <ProjectForm draft={project.draft} providers={REFERENCES.providers} problems={project.problems} today="2026-12-13" locked={project.locked} onChange={project.edit} />
    </ProjectUploadWorkspace>
  );
}

function rowOf(name: string): HTMLElement {
  const row = screen.getByText(name).closest("tr");
  if (!row) throw new Error(`no row for ${name}`);
  return row;
}

beforeEach(() => {
  vi.mocked(createAuditProject).mockReset();
  vi.mocked(previewFiles).mockReset().mockImplementation(async (files) => files.map(preview));
  vi.mocked(uploadNotes).mockReset().mockImplementation(async (form) => acceptedAll(form));
});

describe("a new project's upload", () => {
  it("creates one project and sends the notes once when Create and read is pressed twice quickly", async () => {
    const creating = held();
    vi.mocked(createAuditProject).mockImplementation(async () => {
      await creating.wait;
      return { id: "project-1" } as AuditProject;
    });
    const onDone = vi.fn();
    render(<NewProjectHarness onDone={onDone} />);
    act(() => handOffFiles([fileIn("Ortiz/2025-03/a.pdf")]));
    const start = await screen.findByRole("button", { name: "Create and read 1 note" });
    await waitFor(() => expect(start).toBeEnabled());

    await userEvent.setup().dblClick(start);

    expect(screen.getByRole("textbox", { name: "Name" })).toBeDisabled();
    await act(async () => {
      creating.release();
    });
    await waitFor(() => expect(onDone).toHaveBeenCalledWith("project-1"));
    expect(createAuditProject).toHaveBeenCalledTimes(1);
    expect(uploadNotes).toHaveBeenCalledTimes(1);
    expect(vi.mocked(uploadNotes).mock.calls[0]?.[0].get("project_id")).toBe("project-1");
    expect(onDone).toHaveBeenCalledTimes(1);
  });
});

describe("files a project upload leaves out", () => {
  it("lists them under To check with the regular upload's row actions, and names the files that are not notes", async () => {
    render(
      <ProjectUploadWorkspace
        references={REFERENCES}
        maxFileMb={40}
        scope={{ id: "project-1", providerId: "prov-1" }}
        codes={null}
        startLabel={PROJECT_UPLOAD_TEXT.start.read}
        onDone={vi.fn()}
      />,
    );
    const chosen = ["held.pdf", "rescan.pdf", "old.pdf", "ready.pdf", "notes.txt"].map((name) => fileIn(`Ortiz/2025-03/${name}`));
    act(() => handOffFiles(chosen));
    const table = await screen.findByRole("region", { name: PROJECT_UPLOAD_TEXT.files.toCheck });

    expect(screen.getByText("Not PDF or Word, skipped: notes.txt")).toBeInTheDocument();
    await waitFor(() => expect(within(table).getByText("held.pdf")).toBeInTheDocument());
    expect(within(table).queryByText("ready.pdf")).not.toBeInTheDocument();
    expect(within(rowOf("held.pdf")).getByText("Already uploaded")).toBeInTheDocument();
    expect(within(rowOf("held.pdf")).getByRole("button", { name: "Remove held.pdf" })).toBeInTheDocument();
    expect(within(rowOf("old.pdf")).getByText(GAP)).toBeInTheDocument();
    expect(within(rowOf("old.pdf")).getByRole("textbox", { name: "Date of service for old.pdf" })).toBeEnabled();

    await userEvent.setup().click(within(rowOf("rescan.pdf")).getByRole("button", { name: "Upload anyway, rescan.pdf" }));

    expect(within(rowOf("rescan.pdf")).queryByText("Same visit")).not.toBeInTheDocument();
  });
});

describe("leaving with files prepared", () => {
  it("asks once files are listed, and not before", async () => {
    const ask = vi.spyOn(window, "confirm").mockReturnValue(false);
    render(<NewProjectHarness onDone={vi.fn()} />);
    expect(mayLeave()).toBe(true);
    act(() => handOffFiles([fileIn("Ortiz/2025-03/a.pdf")]));
    await screen.findByRole("button", { name: "Create and read 1 note" });
    expect(mayLeave()).toBe(false);
    expect(ask).toHaveBeenCalledWith("Leave this page? The files listed here have not been sent.");
  });
});
