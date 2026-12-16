import { act, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CODER } from "@/features/queue/__tests__/fixtures";
import { DropOverlay } from "../DropOverlay";
import { receiveDroppedFiles, takeDroppedFiles } from "../droppedFiles";

const navigation = vi.hoisted(() => ({ push: vi.fn(), pathname: "/audits/project-1/upload" }));

vi.mock("next/navigation", () => ({ usePathname: () => navigation.pathname, useRouter: () => navigation }));

function pdf(name: string): File {
  return new File(["%PDF-1.7"], name, { type: "application/pdf" });
}

function dropOnWindow(files: File[]): void {
  const event = new Event("drop", { cancelable: true });
  Object.defineProperty(event, "dataTransfer", { value: { types: ["Files"], files } });
  act(() => {
    window.dispatchEvent(event);
  });
}

afterEach(() => {
  takeDroppedFiles();
});

describe("a note file dropped anywhere in the app", () => {
  it("stays on a page that takes the files, such as a bulk audit project's upload", () => {
    const received = vi.fn();
    const stopReceiving = receiveDroppedFiles(received);
    render(<DropOverlay user={CODER} />);
    const visit = pdf("visit.pdf");

    dropOnWindow([visit]);

    expect(received).toHaveBeenCalledWith([visit]);
    expect(navigation.push).not.toHaveBeenCalled();
    stopReceiving();
  });

  it("opens Upload with the files when the page cannot take them", () => {
    navigation.pathname = "/queue";
    render(<DropOverlay user={CODER} />);
    const visit = pdf("visit.pdf");

    dropOnWindow([visit]);

    expect(navigation.push).toHaveBeenCalledWith("/upload");
    expect(takeDroppedFiles()).toEqual([visit]);
  });
});
