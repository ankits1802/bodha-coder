import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { Provider } from "@/lib/api/types";
import { PlanPanel } from "../components/PlanPanel";
import { newEntry, type References } from "../uploadEntries";
import { CODE_SETS } from "./uploadFixtures";

vi.mock("@/hooks/usePracticeToday", () => ({ usePracticeToday: () => "2026-11-30" }));

const REFERENCES: References = {
  providers: [{ id: "prov-1", name: "Elena Varga", credential: "MD", payer: null } as Provider],
  places: [{ code: "11", name: "Office" }],
  payers: [{ id: "payer-medicare", name: "Medicare Part B", plan_type: "medicare" }],
  codeSets: CODE_SETS,
};

function entries() {
  return [newEntry(new File(["%PDF-1.7"], "a.pdf", { type: "application/pdf" }), "1")];
}

describe("PlanPanel", () => {
  it("offers the payor for all files as a recommended field and passes the choice on", async () => {
    const onPayer = vi.fn();
    const user = userEvent.setup();
    render(
      <PlanPanel entries={entries()} references={REFERENCES} visitType="Established patient" onPlace={vi.fn()} onPayer={onPayer} onVisitType={vi.fn()} />,
    );

    const payer = screen.getByRole("combobox", { name: "Payor for all, Recommended" });
    expect(payer).toHaveTextContent("None");
    await user.click(payer);
    await user.click(screen.getByRole("option", { name: "Medicare Part B" }));

    expect(onPayer).toHaveBeenCalledWith("payer-medicare");
  });

  it("shows no payor field while the practice lists no payors", () => {
    render(
      <PlanPanel
        entries={entries()}
        references={{ ...REFERENCES, payers: [] }}
        visitType="Established patient"
        onPlace={vi.fn()}
        onPayer={vi.fn()}
        onVisitType={vi.fn()}
      />,
    );
    expect(screen.queryByRole("combobox", { name: /Payer for all/ })).not.toBeInTheDocument();
  });

  it("refuses a date of service after the practice's today and takes today itself", () => {
    const onPlace = vi.fn();
    render(
      <PlanPanel entries={entries()} references={REFERENCES} visitType="Established patient" onPlace={onPlace} onPayer={vi.fn()} onVisitType={vi.fn()} />,
    );
    const field = screen.getByRole("textbox", { name: "Date of service for all" });

    fireEvent.change(field, { target: { value: "1 Dec 2026" } });
    fireEvent.blur(field);
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(onPlace).not.toHaveBeenCalled();

    fireEvent.change(field, { target: { value: "30 Nov 2026" } });
    expect(onPlace).toHaveBeenLastCalledWith({ serviceDate: "2026-11-30" });
  });

  it("clears a shared date of service while the typed one cannot be read", () => {
    const onPlace = vi.fn();
    const dated = entries().map((entry) => ({ ...entry, serviceDate: "2026-11-25" }));
    render(<PlanPanel entries={dated} references={REFERENCES} visitType="Established patient" onPlace={onPlace} onPayer={vi.fn()} onVisitType={vi.fn()} />);
    fireEvent.change(screen.getByRole("textbox", { name: /date of service/i }), { target: { value: "11/2" } });
    expect(onPlace).toHaveBeenCalledWith({ serviceDate: "" });
  });
});
