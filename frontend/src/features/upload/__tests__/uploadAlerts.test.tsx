import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { SkippedFiles } from "../components/SkippedFiles";
import { UPLOAD_TEXT } from "../strings";

describe("upload alerts", () => {
  it("says how many files could not be read, as DESIGN writes it, with no instruction after it", () => {
    expect(UPLOAD_TEXT.files.previewFailed(1)).toBe("1 file could not be read");
    expect(UPLOAD_TEXT.files.previewFailed(3)).toBe("3 files could not be read");
  });

  it("names the skipped files and why, and counts them past five", () => {
    const { rerender } = render(<SkippedFiles names={["notes.txt", "scan.tiff"]} />);
    expect(screen.getByText("Not PDF or Word, skipped: notes.txt, scan.tiff")).toBeInTheDocument();

    rerender(<SkippedFiles names={["a.txt", "b.txt", "c.txt", "d.txt", "e.txt", "f.txt"]} />);
    expect(screen.getByText("6 files not PDF or Word, skipped")).toBeInTheDocument();
  });
});
