import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { NoteRule } from "@/lib/api/types";
import { RulesSection } from "../components/RulesSection";
import { flaggedRules, orderedRules } from "../noteRules";
import { QuoteFocusContext, useFocusedQuote } from "../quoteFocus";

const ROS = "Is the review of systems missing or not documented system by system?";
const EXAM = "Is the physical exam missing or not documented system by system?";
const THIN = "Does the physical exam cover fewer than four body systems?";
const SOURCE = "Look for system wise ROS and physical exam";
const BLANKET = "ROS negative except as noted in HPI";

function asked(id: string, question: string, status: NoteRule["status"], quote: string | null = null, codes: string[] = []): NoteRule {
  return { id, kind: "custom", params: { question, codes }, source: SOURCE, status, quote };
}

const MET = asked("exam", EXAM, "met");
const FLAGGED = asked("ros", ROS, "flagged", BLANKET);
const OUTSIDE = asked("thin", THIN, "not_applicable", null, ["99214"]);
const UNREAD = { id: "signature", kind: "required_element_absent", params: { element: "signature" }, source: "Flag unsigned notes", status: "not_checked", quote: null } as NoteRule;

function Focusing({ rules }: { rules: NoteRule[] }) {
  const { focused, api } = useFocusedQuote();
  return (
    <QuoteFocusContext value={api}>
      <RulesSection rules={rules} />
      <output>{focused?.quote ?? ""}</output>
    </QuoteFocusContext>
  );
}

describe("the rules on a note's overview", () => {
  it("orders flagged, not checked, met, then doesn't apply, keeping the project's order within each", () => {
    const second = asked("ros-2", ROS, "flagged");
    expect(orderedRules([OUTSIDE, MET, FLAGGED, UNREAD, second]).map((rule) => rule.id)).toEqual(["ros", "ros-2", "signature", "exam", "thin"]);
    expect(flaggedRules([OUTSIDE, MET, FLAGGED, UNREAD]).map((rule) => rule.id)).toEqual(["ros"]);
  });

  it("shows each rule's question with its status in words under a Rules heading", () => {
    render(<RulesSection rules={[OUTSIDE, MET, FLAGGED, UNREAD]} />);
    const section = screen.getByRole("region", { name: "Rules" });
    expect(section).toHaveAttribute("id", "note-rules");
    expect(within(section).getByRole("heading", { level: 2, name: "Rules" })).toHaveClass("text-heading-accent");
    const rows = within(section).getAllByRole("listitem");
    expect(rows.map((row) => within(row).getByRole("heading", { level: 3 }).textContent)).toEqual([ROS, "Signature is missing", EXAM, THIN]);
    expect(rows.map((row) => row.lastElementChild?.textContent)).toEqual(["Flagged", "Not checked", "Met", "Doesn't apply"]);
    expect(within(rows[0] as HTMLElement).getByText("Flagged").querySelector("[aria-hidden='true']")).toHaveClass("bg-bad");
    expect(within(rows[2] as HTMLElement).getByText("Met")).toHaveClass("text-ok-text");
    expect(within(rows[2] as HTMLElement).getByText("Met").querySelector("svg")).toBeInTheDocument();
    expect(within(rows[1] as HTMLElement).getByText("Not checked")).toHaveClass("text-secondary");
    expect(within(rows[3] as HTMLElement).getByText("Doesn't apply")).toHaveClass("text-secondary");
  });

  it("quotes the words a flagged rule was answered from and shows them in the note", async () => {
    render(<Focusing rules={[MET, FLAGGED]} />);
    const row = screen.getAllByRole("listitem")[0] as HTMLElement;
    expect(within(row).getByText(`“${BLANKET}”`)).toHaveClass("text-secondary");
    const show = within(row).getByRole("button", { name: `Show in note, ${ROS}` });
    expect(show).toHaveTextContent("Show in note");
    expect(show).toHaveAttribute("aria-pressed", "false");
    await userEvent.setup().click(show);
    expect(screen.getByRole("status")).toHaveTextContent(BLANKET);
    expect(show).toHaveAttribute("aria-pressed", "true");
    expect(screen.getAllByRole("button")).toHaveLength(1);
  });

  it("shows the quote without a Show in note button where no note is open beside it", () => {
    render(<RulesSection rules={[FLAGGED]} />);
    expect(screen.getByText(`“${BLANKET}”`)).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("shows nothing when the note has no rules", () => {
    const { container } = render(<RulesSection rules={[]} />);
    expect(container).toBeEmptyDOMElement();
  });
});
