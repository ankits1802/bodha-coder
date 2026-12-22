import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { handOffFiles } from "@/components/shared/upload-drop/droppedFiles";
import { ApiError } from "@/lib/api/errors";
import type { Provider } from "@/lib/api/types";
import { previewFiles, uploadNotes } from "@/lib/api/uploads";
import { ProjectUploadWorkspace } from "../components/ProjectUploadWorkspace";
import { PROJECT_UPLOAD_TEXT } from "../projectStrings";
import type { References } from "../uploadEntries";
import { acceptedAll, CODE_SETS, filePreview } from "./uploadFixtures";

vi.mock("@/lib/api/uploads", async (original) => ({
  ...(await original<typeof import("@/lib/api/uploads")>()),
  previewFiles: vi.fn(),
  uploadNotes: vi.fn(),
}));

const REFERENCES: References = {
  providers: [{ id: "prov-1", name: "Elena Varga", credential: "MD", place_code: "11", payer: null, active: true } as Provider],
  places: [{ code: "11", name: "Office" }],
  payers: [],
  codeSets: CODE_SETS,
};
const REFUSAL = "Password protected; save it without a password";

function fileIn(name: string): File {
  const file = new File([`%PDF Ortiz/2025-03/${name}`], name, { type: "application/pdf" });
  Object.defineProperty(file, "webkitRelativePath", { value: `Ortiz/2025-03/${name}` });
  return file;
}

function names(form: FormData): string[] {
  return (form.getAll("files") as File[]).map((file) => file.name);
}

async function uploadInto(onDone: (projectId: string) => void): Promise<void> {
  render(
    <ProjectUploadWorkspace
      references={REFERENCES}
      maxFileMb={40}
      scope={{ id: "project-1", providerId: "prov-1" }}
      codes={null}
      startLabel={PROJECT_UPLOAD_TEXT.start.read}
      onDone={onDone}
    />,
  );
  act(() => handOffFiles([fileIn("visit.pdf"), fileIn("locked.pdf")]));
  const start = await screen.findByRole("button", { name: "Read 2 notes" });
  await waitFor(() => expect(start).toBeEnabled());
  await userEvent.setup().click(start);
}

beforeEach(() => {
  vi.mocked(previewFiles)
    .mockReset()
    .mockImplementation(async (files) =>
      files.map((file) => filePreview({ file_name: file.name, cpt: "99310", provider_id: "prov-1", service_date: "2025-03-14" })),
    );
  vi.mocked(uploadNotes).mockReset();
});

describe("the end of a project upload", () => {
  it("names the file the server refused with its reason and opens the project only when Open project is pressed", async () => {
    vi.mocked(uploadNotes).mockImplementation(async (form) => {
      if (names(form).includes("locked.pdf")) throw new ApiError(422, "invalid", REFUSAL);
      return acceptedAll(form);
    });
    const onDone = vi.fn();

    await uploadInto(onDone);

    expect(await screen.findByRole("heading", { level: 2, name: "Upload Complete" })).toHaveFocus();
    expect(screen.getByText("1 note is being read.")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent(`locked.pdf · ${REFUSAL}`);
    expect(screen.queryByRole("button", { name: "Upload more" })).not.toBeInTheDocument();
    expect(onDone).not.toHaveBeenCalled();

    await userEvent.setup().click(screen.getByRole("button", { name: "Open project" }));

    expect(onDone).toHaveBeenCalledWith("project-1");
    expect(onDone).toHaveBeenCalledTimes(1);
  });

  it("names the files the server left out as billed outside the project's codes before it opens the project", async () => {
    vi.mocked(uploadNotes).mockImplementation(async (form) => {
      const sent = acceptedAll(form);
      return { ...sent, accepted: sent.accepted.filter((name) => name !== "locked.pdf"), outside_codes: names(form).filter((name) => name === "locked.pdf") };
    });
    const onDone = vi.fn();

    await uploadInto(onDone);

    expect(await screen.findByRole("heading", { level: 2, name: "Upload Complete" })).toHaveFocus();
    expect(screen.getByText("1 note is being read.")).toBeInTheDocument();
    expect(screen.getByText("Billed outside the project's codes, left out: locked.pdf")).toBeInTheDocument();
    expect(onDone).not.toHaveBeenCalled();

    await userEvent.setup().click(screen.getByRole("button", { name: "Open project" }));

    expect(onDone).toHaveBeenCalledWith("project-1");
  });

  it("opens the project straight away when the server refused nothing", async () => {
    vi.mocked(uploadNotes).mockImplementation(async (form) => acceptedAll(form));
    const onDone = vi.fn();

    await uploadInto(onDone);

    await waitFor(() => expect(onDone).toHaveBeenCalledWith("project-1"));
    expect(onDone).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("heading", { name: "Upload Complete" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Open project" })).not.toBeInTheDocument();
  });
});
