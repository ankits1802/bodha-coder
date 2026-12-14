import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import type { PickerConfig } from "@/lib/api/types";
import { DropZone } from "../components/FilePicker";
import { DriveStatus } from "../components/GoogleDrive";
import { useGoogleDrive } from "../useGoogleDrive";

export const fetchMock = vi.fn<typeof fetch>();

export function DriveHarness({ picker, onFiles }: { picker: PickerConfig | null; onFiles: (files: File[]) => void }) {
  const drive = useGoogleDrive(picker, onFiles);
  return (
    <>
      <DriveStatus run={drive.run} />
      <DropZone onFiles={onFiles} drive={drive} />
    </>
  );
}

export function answerWith(answers: Record<string, () => Response | Promise<Response>>): void {
  fetchMock.mockImplementation(async (input) => {
    const answer = answers[String(input)] ?? answers[new URL(String(input)).pathname];
    if (!answer) throw new Error(`unexpected request ${String(input)}`);
    return answer();
  });
}

export function requestedUrls(): string[] {
  return fetchMock.mock.calls.map(([input]) => String(input));
}

export async function pressDrive(): Promise<void> {
  await userEvent.setup().click(screen.getByRole("button", { name: "Google Drive" }));
}
