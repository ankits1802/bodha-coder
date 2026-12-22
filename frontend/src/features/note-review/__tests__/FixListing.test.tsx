import { screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { chooseFix } from "@/lib/api/notes";
import { finding } from "./fixtures";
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

const GAP_FINDING = finding({ kind: "cdi_gap", key: "gap-2", code_before: null, title: "Kidney disease stage", reasoning: "No stage is documented.", evidence: ["CKD, stable"] });

describe("the words of an item", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    navigation.search = "tab=fix";
    vi.stubGlobal("requestAnimationFrame", () => 0);
  });

  it("names a gap by its finding with the note's words under it, and shows the question asked when it opens", async () => {
    const user = renderPanel([GAP_FINDING], { fixes: [KIDNEY] });
    const row = screen.getByRole("button", { name: /^Kidney disease stage/ });
    expect(row).toHaveTextContent("“CKD, stable”");
    expect(row).toHaveTextContent("Specificity");
    expect(screen.queryByText(KIDNEY.text)).not.toBeInTheDocument();
    await user.click(row);
    expect(screen.getByText(KIDNEY.text)).toBeInTheDocument();
    expect(screen.getByText("No stage is documented.")).toBeInTheDocument();
  });

  it("falls back to the note's words, or to the whole sentence, when the finding is gone", () => {
    renderPanel(undefined, { fixes: [ANXIETY, UNNAMED, FALLS] });
    const names = screen.getAllByRole("checkbox").map((box) => box.getAttribute("aria-label"));
    expect(names.slice(0, 3)).toEqual(["Include: Anxiety with increased agitation", `Include: ${UNNAMED.text}`, "Include: Falls not addressed"]);
  });

  it("lets one item be left out alone", async () => {
    const user = renderPanel(undefined, { fixes: [ANXIETY, KIDNEY] });
    expect(screen.getByText("3 of 3 included")).toBeInTheDocument();
    await user.click(screen.getByRole("checkbox", { name: "Include: CKD, stable" }));
    expect(chooseFix).toHaveBeenCalledWith("note-1", "gap-2", true);
    expect(await screen.findByText("2 of 3 included")).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Include: Anxiety with increased agitation" })).toBeChecked();
  });

  it("says what is weak about the visit's reason, even when that is not sent to the provider", () => {
    renderPanel(undefined, { fixes: [{ ...NECESSITY, detail: UNDEFENDED, provider_detail: null }] });
    expect(screen.getByRole("button", { name: /^Reason for Visit/ })).toHaveTextContent(UNDEFENDED);
  });

  it("sends the weakness to the provider with its sentence when the server allows it", async () => {
    const user = renderPanel(undefined, { fixes: [NECESSITY] });
    await user.click(screen.getByRole("radio", { name: "Message" }));
    expect(screen.getAllByRole("listitem")[0]).toHaveTextContent(`${NECESSITY_SENTENCE}${WEAK}`);
  });
});
