import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { EstimateTable } from "../components/EstimateTable";
import { PeopleTable } from "../components/PeopleTable";
import { ProviderTable } from "../components/ProviderTable";

describe("EstimateTable", () => {
  it("lists each provider's estimated Medicare national difference with its sign", () => {
    render(
      <EstimateTable
        estimates={{
          notes: 3,
          difference: -16.36,
          providers: [
            { provider_name: "Elena Varga", notes: 2, difference: -16.36 },
            { provider_name: "Omar Haddad", notes: 1, difference: 40.42 },
          ],
        }}
      />,
    );

    const table = screen.getByRole("table", { name: "Estimated Medicare national difference by provider" });
    const rows = within(table).getAllByRole("row");
    expect(rows[1]).toHaveTextContent("Elena Varga2-$16.36");
    expect(rows[2]).toHaveTextContent("Omar Haddad1+$40.42");
  });

  it("says so when no approved note has an estimate", () => {
    render(<EstimateTable estimates={{ notes: 0, difference: 0, providers: [] }} />);

    expect(screen.getByText("No approved notes with an estimate in this period")).toBeInTheDocument();
  });
});

describe("PeopleTable", () => {
  it("shows approvals, the median wait and the share changed in review", () => {
    render(
      <PeopleTable
        people={[
          { id: "u1", name: "Ana Ruiz", approved: 4, median_minutes: 7.5, changed: 1 },
          { id: "u2", name: "Ben Okafor", approved: 2, median_minutes: 90, changed: 0 },
          { id: "u3", name: "Chen Li", approved: 1, median_minutes: null, changed: 1 },
        ]}
      />,
    );

    const rows = within(screen.getByRole("table", { name: "Approvals by person in this period" })).getAllByRole("row");
    expect(rows[1]).toHaveTextContent("Ana Ruiz47.5 min25%");
    expect(rows[2]).toHaveTextContent("Ben Okafor21.5 h0%");
    expect(rows[3]).toHaveTextContent("Chen Li1—100%");
  });
});

describe("ProviderTable", () => {
  it("shows each provider's visits, outcomes, answers on a visit level, queries, flags, high risks, straight-to-billing and copied-text counts for the month", () => {
    render(
      <ProviderTable
        month="October 2026"
        providers={[
          {
            provider_id: "p1",
            provider_name: "Elena Varga",
            notes: 1250,
            matched: 900,
            billed_too_high: 200,
            billed_too_low: 50,
            asked: 120,
            flagged: 7,
            high_risk: 4,
            straight_to_billing: 780,
            copied_text: 12,
            accepted_lower: 31,
            added_addendum: 9,
            approved_higher: 6,
            kept_billed: 2,
          },
          {
            provider_id: "p2",
            provider_name: "Omar Haddad",
            notes: 2,
            matched: 1,
            billed_too_high: 1,
            billed_too_low: 0,
            asked: 0,
            flagged: 0,
            high_risk: 0,
            straight_to_billing: 2,
            copied_text: 0,
            accepted_lower: 0,
            added_addendum: 1,
            approved_higher: 0,
            kept_billed: 0,
          },
        ]}
      />,
    );

    const table = screen.getByRole("table", { name: "Providers in October 2026" });
    const headers = within(table).getAllByRole("columnheader").map((cell) => cell.textContent);
    expect(headers).toEqual([
      "Provider",
      "Notes",
      "Matched",
      "Billed too high",
      "Billed too low",
      "Accepted the lower level",
      "Added an addendum",
      "Approved the higher level",
      "Kept the billed level",
      "Sent to provider",
      "Flagged",
      "High risk",
      "Straight to billing",
      "Copied text",
    ]);
    const [, varga, haddad] = within(table).getAllByRole("row") as [HTMLElement, HTMLElement, HTMLElement];
    expect(within(varga).getAllByRole("cell").map((cell) => cell.textContent)).toEqual(["Elena Varga", "1,250", "900", "200", "50", "31", "9", "6", "2", "120", "7", "4", "780", "12"]);
    expect(within(haddad).getAllByRole("cell").map((cell) => cell.textContent)).toEqual(["Omar Haddad", "2", "1", "1", "0", "0", "1", "0", "0", "0", "0", "0", "2", "0"]);
  });

  it("keeps each provider's name in view while the counts scroll sideways", () => {
    render(<ProviderTable month="October 2026" providers={[]} />);

    expect(screen.getByRole("columnheader", { name: "Provider" })).toHaveClass("sticky", "left-0");
  });
});
