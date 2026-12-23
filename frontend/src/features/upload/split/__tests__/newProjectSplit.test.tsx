import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { handOffFiles } from "@/components/shared/upload-drop/droppedFiles";
import { createAuditProject } from "@/lib/api/audits";
import { getSource, getSources, holdFile } from "@/lib/api/sources";
import type { AuditProject, Provider } from "@/lib/api/types";
import { previewFiles } from "@/lib/api/uploads";
import { CODE_SETS, filePreview } from "../../__tests__/uploadFixtures";
import { ProjectUploadWorkspace } from "../../components/ProjectUploadWorkspace";
import { EVERY_VISIT, type ProjectDraft } from "../../projectDraft";
import type { References } from "../../uploadEntries";
import { useNewProject } from "../../useNewProject";
import { heldFile } from "./splitFixtures";

vi.mock("@/lib/api/audits", async (original) => ({ ...(await original<typeof import("@/lib/api/audits")>()), createAuditProject: vi.fn() }));
vi.mock("@/lib/api/sources", async (original) => ({
  ...(await original<typeof import("@/lib/api/sources")>()),
  getSource: vi.fn(),
  getSources: vi.fn(),
  holdFile: vi.fn(),
}));
vi.mock("@/lib/api/uploads", async (original) => ({ ...(await original<typeof import("@/lib/api/uploads")>()), previewFiles: vi.fn() }));

const DRAFT: ProjectDraft = { name: "Ortiz 2025", providerId: "prov-1", codes: EVERY_VISIT, otherCodes: "", start: "2025-01-01", end: "2025-12-31" };
const REFERENCES: References = {
  providers: [{ id: "prov-1", name: "Elena Varga", credential: "MD", place_code: "11", payer: null, active: true } as Provider],
  places: [{ code: "11", name: "Office" }],
  payers: [],
  codeSets: CODE_SETS,
};

function NewProjectHarness() {
  const project = useNewProject(DRAFT);
  return (
    <ProjectUploadWorkspace
      references={REFERENCES}
      maxFileMb={40}
      scope={{ id: project.id, providerId: DRAFT.providerId }}
      codes={null}
      startLabel={(count) => `Create and read ${count}`}
      prepare={project.prepare}
      onDone={vi.fn()}
    />
  );
}

beforeEach(() => {
  const reading = heldFile({ state: "reading", file_name: "day.pdf", project_id: "project-1" });
  vi.mocked(createAuditProject).mockReset().mockResolvedValue({ id: "project-1" } as AuditProject);
  vi.mocked(getSource).mockReset().mockResolvedValue(reading);
  vi.mocked(getSources)
    .mockReset()
    .mockImplementation(async (projectId) => (projectId === "project-1" ? [reading] : []));
  vi.mocked(holdFile).mockReset().mockResolvedValue(reading);
  vi.mocked(previewFiles)
    .mockReset()
    .mockResolvedValue([filePreview({ needs_split: true })]);
});

describe("splitting a file in a new project", () => {
  it("lists the file under Files to Split when the person goes back to the files", async () => {
    render(<NewProjectHarness />);
    act(() => handOffFiles([new File(["%PDF"], "day.pdf", { type: "application/pdf" })]));
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Split day.pdf" }));
    await user.click(await screen.findByRole("button", { name: "Back to files" }));

    expect(holdFile).toHaveBeenCalledWith(expect.any(File), "project-1");
    expect(await screen.findByRole("region", { name: "Files to Split" })).toHaveTextContent("day.pdf");
  });
});
