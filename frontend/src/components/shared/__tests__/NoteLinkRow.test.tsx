import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { QueueRow } from "@/lib/api/types";
import { NoteLinkRow } from "../NoteLinkRow";

const ROW: QueueRow = {
  id: "note 1",
  patient_name: "Marisol Reyes",
  provider_name: "Elena Varga",
  service_date: "2026-11-25",
  status: "ready",
  lane: "compliance",
  lane_reason: "levels_too_high",
  level_group: "billed_higher",
  headline: "2 levels too high",
  place_code: "11",
  visit_type: "Established patient",
  flag_reason: null,
  flagged_by: null,
  analysis_id: "analysis-1",
  due_at: "2026-11-27T18:00:00Z",
  file_name: "visit-note.pdf",
  assigned_to: null,
  payer: null,
  assignee_name: null,
  billed: ["99215"],
  suggested: ["99213"],
  em_action: "lower",
  visit_code: "99213",
  impact_cents: -8_000,
  batch_id: "run-1",
  failure: null,
};

describe("a note row", () => {
  it("links to its note in the lane it was listed under", () => {
    render(
      <ul>
        <NoteLinkRow row={ROW} lane="compliance" placeNames={{ "11": "Office" }} />
      </ul>,
    );

    expect(screen.getByRole("link")).toHaveAttribute("href", "/notes/note%201?lane=compliance");
  });
});
