import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import type { PickerConfig } from "@/lib/api/types";
import { DropZone } from "../components/FilePicker";
import { DriveStatus } from "../components/GoogleDrive";
import { UPLOAD_TEXT } from "../strings";
import { useGoogleDrive } from "../useGoogleDrive";
import { MAX_FILE_MB } from "./googleDriveFakes";

export const fetchMock = vi.fn<typeof fetch>();

export function DriveHarness({ picker, onFiles }: { picker: PickerConfig | null; onFiles: (files: File[]) => void }) {
  const drive = useGoogleDrive(picker, MAX_FILE_MB, onFiles);
  return (
    <>
      <DriveStatus drive={drive} />
      <DropZone onFiles={onFiles} drive={drive} />
    </>
  );
}

export function answerWith(answers: Record<string, () => Response | Promise<Response>>): void {
  fetchMock.mockImplementation(async (input) => {
    const answer = answers[String(input)] ?? answers[new URL(String(input), window.location.origin).pathname];
    if (!answer) throw new Error(`unexpected request ${String(input)}`);
    return answer();
  });
}

export function answerInTurn(responses: Response[]): () => Response {
  return () => {
    const next = responses.shift();
    if (!next) throw new Error("no answer left");
    return next;
  };
}

export function requestedUrls(): string[] {
  return fetchMock.mock.calls.map(([input]) => String(input));
}

export function requestsTo(url: string): number {
  return requestedUrls().filter((requested) => requested === url).length;
}

export function driveButton(name: string = UPLOAD_TEXT.drive.choose): HTMLElement {
  return screen.getByRole("button", { name });
}

export async function pressDrive(name: string = UPLOAD_TEXT.drive.choose): Promise<void> {
  await userEvent.setup().click(await screen.findByRole("button", { name }));
}
