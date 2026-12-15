import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { BatchProgress } from "@/lib/api/types";
import { BeingRead } from "../components/BeingRead";

const LATEST: BatchProgress = { id: "batch-9", run_id: "run-9", project_id: null, provider_name: "Elena Varga", service_date: "2023-12-08", place_code: "11", counts: { queued: 2, ready: 1 } };

describe("BeingRead", () => {
  it("sums the uploads it does not list in one row that leads to every upload", () => {
    const more = { batches: 742, counts: { queued: 2_900, reading: 100, ready: 1_000 } };
    render(<BeingRead batches={[LATEST]} more={more} placeNames={{ "11": "Office" }} canUpload canOpenQueue />);
    const rows = within(screen.getByRole("list")).getAllByRole("listitem");
    expect(rows).toHaveLength(2);
    expect(rows[1]).toHaveTextContent("742 more uploads");
    expect(rows[1]).toHaveTextContent("1,000 of 4,000");
    expect(rows[1]).toHaveTextContent("3,000 being read");
    expect(within(rows[1] as HTMLElement).getByRole("link", { name: "All uploads" })).toHaveAttribute("href", "/upload");
  });

  it("opens the queue on the batch an upload with failed reads belongs to, or on Earlier notes for one from before batches", () => {
    const failed = { ...LATEST, counts: { failed: 1, ready: 1 } };
    render(<BeingRead batches={[failed, { ...failed, id: "batch-1", run_id: null }]} more={null} placeNames={{ "11": "Office" }} canUpload canOpenQueue />);
    const links = within(screen.getByRole("list")).getAllByRole("link");
    expect(links.map((link) => link.getAttribute("href"))).toEqual(["/queue?batch=run-9", "/queue?batch=earlier"]);
  });

  it("opens a bulk audit upload's batch in its project's queue", () => {
    render(<BeingRead batches={[{ ...LATEST, project_id: "project-1", counts: { failed: 1, ready: 1 } }]} more={null} placeNames={{ "11": "Office" }} canUpload canOpenQueue />);
    expect(within(screen.getByRole("list")).getByRole("link")).toHaveAttribute("href", "/queue?project=project-1&batch=run-9");
  });

  it("lists only the batches when every recent upload is shown", () => {
    render(<BeingRead batches={[LATEST]} more={null} placeNames={{ "11": "Office" }} canUpload canOpenQueue />);
    expect(within(screen.getByRole("list")).getAllByRole("listitem")).toHaveLength(1);
    expect(screen.queryByRole("link", { name: "All uploads" })).not.toBeInTheDocument();
  });
});
