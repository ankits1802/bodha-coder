import { screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { chooseFix } from "@/lib/api/notes";
import { renderPanel } from "./panelHarness";

const navigation = vi.hoisted(() => ({ search: "", replace: vi.fn() }));

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(navigation.search),
  usePathname: () => "/notes/note-1",
  useRouter: () => ({ replace: navigation.replace, push: vi.fn() }),
}));
vi.mock("@/lib/api/notes", () => ({ saveDecisions: vi.fn(), saveBilledCodes: vi.fn(), chooseFix: vi.fn() }));
vi.mock("@/lib/api/defensibility", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/defensibility")>()),
  getNoteDay: () => new Promise(() => {}),
}));

const GAP_LEAD = "Please document any further detail you can confirm about these diagnoses:";
const FINDING_LEAD = "Please review and document, if they apply to this visit:";
const NECESSITY_SENTENCE = "Please document the reason for this visit and the clinical need for the care you provided.";
const WEAK = "Medical documentation is weak. Vital signs are missing despite the diagnoses; the plan relies on a non-specific 'continue'.";
const UNDEFENDED = "The plan relies on a non-specific 'continue' and the claim cannot be defended.";

function gap(key: string, quote: string) {
  const text = `Please document any further detail you can confirm about “${quote}”.`;
  return { key, group: "specificity", text, finding_key: key, asked: false, left_out: false, listing: { lead: GAP_LEAD, label: quote } } as const;
}

const ANXIETY = gap("gap-1", "Anxiety with increased agitation");
const KIDNEY = gap("gap-2", "CKD, stable");
const UNNAMED = { key: "gap-3", group: "specificity", text: "Please document any further detail you can confirm about the diagnoses in this note.", finding_key: "gap-3", asked: false, left_out: false, listing: null } as const;
const FALLS = {
  key: "finding:0",
  group: "finding",
  text: "Please review and document, if it applies to this visit: Falls not addressed.",
  finding_key: "finding:0",
  asked: false,
  left_out: false,
  listing: { lead: FINDING_LEAD, label: "Falls not addressed" },
} as const;
const NECESSITY = { key: "necessity", group: "necessity", text: NECESSITY_SENTENCE, finding_key: null, asked: false, left_out: false, detail: WEAK, provider_detail: WEAK } as const;

describe("To fix lists a section's items under one sentence", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    navigation.search = "tab=fix";
    vi.stubGlobal("requestAnimationFrame", () => 0);
  });

  it("says the specificity sentence once and lists each diagnosis's words under it", () => {
    renderPanel(undefined, { fixes: [ANXIETY, KIDNEY] });
    const section = screen.getByRole("region", { name: "Specificity" });
    expect(within(section).getAllByText(GAP_LEAD)).toHaveLength(1);
    const rows = within(section).getAllByRole("listitem");
    expect(rows.map((row) => within(row).getByRole("heading", { level: 4 }).textContent?.trim())).toEqual([
      "Anxiety with increased agitation CDI · Specificity gaps",
      "CKD, stable CDI · Specificity gaps",
    ]);
    expect(within(section).queryByText(ANXIETY.text)).not.toBeInTheDocument();
  });

  it("says the findings sentence once over a single finding too", () => {
    renderPanel(undefined, { fixes: [FALLS] });
    const section = screen.getByRole("region", { name: "Findings" });
    expect(within(section).getByText(FINDING_LEAD)).toBeInTheDocument();
    expect(within(section).getByRole("heading", { level: 4 })).toHaveTextContent("Falls not addressed");
  });

  it("keeps a switch for each listed item, so one can be left out alone", async () => {
    const user = renderPanel(undefined, { fixes: [ANXIETY, KIDNEY] });
    expect(screen.getByText("3 of 3 included")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: `Leave out: ${KIDNEY.text}` }));
    expect(chooseFix).toHaveBeenCalledWith("note-1", "gap-2", true);
    expect(await screen.findByText("2 of 3 included")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: `Leave out: ${ANXIETY.text}` })).toHaveAttribute("aria-pressed", "false");
  });

  it("keeps an item that cannot name its diagnosis in its own sentence, apart from the list", () => {
    renderPanel(undefined, { fixes: [ANXIETY, UNNAMED] });
    const section = screen.getByRole("region", { name: "Specificity" });
    const lists = within(section).getAllByRole("list");
    expect(lists).toHaveLength(2);
    expect(lists[0]).toHaveTextContent("Anxiety with increased agitation");
    expect(lists[1]).toHaveTextContent(UNNAMED.text);
    expect(within(section).getByText(GAP_LEAD).nextElementSibling).toBe(lists[0]);
    expect(lists[1]?.previousElementSibling?.tagName).not.toBe("P");
  });
});

describe("Medical necessity says what is weak under its sentence", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    navigation.search = "tab=fix";
    vi.stubGlobal("requestAnimationFrame", () => 0);
  });

  it("shows the weakness under the sentence and keeps the row named by the sentence", () => {
    renderPanel(undefined, { fixes: [NECESSITY] });
    const section = screen.getByRole("region", { name: "Medical necessity" });
    const row = within(section).getByRole("button", { name: `${NECESSITY_SENTENCE} CDI · Medical necessity` });
    expect(row).toHaveTextContent(`${NECESSITY_SENTENCE} ${WEAK}`);
    expect(screen.getByRole("button", { name: `Leave out: ${NECESSITY_SENTENCE}` })).toBeInTheDocument();
  });

  it("still shows the coder a weakness that is not sent to the provider", () => {
    renderPanel(undefined, { fixes: [{ ...NECESSITY, detail: UNDEFENDED, provider_detail: null }] });
    const section = screen.getByRole("region", { name: "Medical necessity" });
    expect(within(section).getAllByText(UNDEFENDED).length).toBeGreaterThan(0);
  });
});
