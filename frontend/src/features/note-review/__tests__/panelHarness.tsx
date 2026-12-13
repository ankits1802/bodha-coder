import { render } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { vi } from "vitest";
import { useQueryParams } from "@/hooks/useQueryParams";
import { chooseFix, saveDecisions } from "@/lib/api/notes";
import type { NoteDetail } from "@/lib/api/types";
import { ReviewPanel } from "../components/ReviewPanel";
import { withChoices } from "../decisionFlow";
import { noteFixes } from "../fixChoices";
import { SectionsContext, useOpenSections } from "../openSections";
import { reviewPermissions } from "../permissions";
import { reviewView } from "../reviewView";
import { useDecisions } from "../useDecisions";
import { useFixChoices } from "../useFixChoices";
import { useNoteEntries } from "../useNoteEntries";
import { useOverridePrompt } from "../useOverridePrompt";
import type { ReviewActions } from "../useReviewActions";
import { finding, noteDetail } from "./fixtures";

export const EM = finding({ kind: "em", key: "em", action: "lower", code_before: "99215", code_after: "99213", choice: "accept", allowed: ["accept", "keep"], departing_choices: ["keep"], amount_change: -96.4 });
export const QUERY = finding({ kind: "cdi_query", key: "cdiq-1", action: "ask", code_before: null, choice: "ask", allowed: ["ask", "skip"], title: "Stage of the kidney disease" });
export const SUSPECTED = finding({ key: "hcc:18", action: "add", code_before: null, code_after: "E11.9", choice: "skip", allowed: ["add", "skip"], title: "Diabetes" });
export const SUPPORTED = [finding({}), finding({ key: "dx:E78.5", code_before: "E78.5", title: "Hyperlipidemia" })];
const BILLED = { kind: "billed", revision: 1, codes: [{ code: "99215", type: "CPT", modifiers: [] }], reason: "upload", by: null, role: null, at: "2026-11-27T09:00:00Z", override_reason: null, override_note: null };
const ACTIONS = { remind: vi.fn(), cancelRequest: vi.fn(), remindPending: false, cancelPending: false, remindError: null } as unknown as ReviewActions;

function Harness({ initial }: { initial: NoteDetail }) {
  const [detail, setDetail] = useState(initial);
  const decisions = useDecisions(detail, setDetail);
  const prompt = useOverridePrompt(decisions);
  const query = useQueryParams();
  const view = reviewView({ filter: query.get("filter"), tab: query.get("tab"), history: query.get("history") });
  const sections = useOpenSections(detail);
  const entries = useNoteEntries(detail, view.tab, sections);
  const fixes = useFixChoices(detail.note.id, setDetail);
  return (
    <SectionsContext value={sections}>
      <ReviewPanel
        detail={detail}
        permissions={reviewPermissions("coder", detail)}
        actions={ACTIONS}
        decisions={decisions}
        prompt={prompt}
        onReplace={setDetail}
        onAsk={null}
        view={view}
        onView={query.update}
        entries={entries}
        fixes={fixes}
      />
    </SectionsContext>
  );
}

export function renderPanel(findings = [EM, QUERY, SUSPECTED, ...SUPPORTED], overrides: Partial<NoteDetail> = {}) {
  const detail = noteDetail(findings, { history: { ...noteDetail([]).history, code_sets: [BILLED] } as never, ...overrides });
  vi.mocked(saveDecisions).mockImplementation((_, choices) => Promise.resolve(withChoices(detail, choices)));
  if (vi.isMockFunction(chooseFix)) {
    const fixes = (key: string, leftOut: boolean) => noteFixes(detail).map((item) => (item.key === key ? { ...item, left_out: leftOut } : item));
    vi.mocked(chooseFix).mockImplementation((_, key, leftOut) => Promise.resolve({ ...detail, fixes: fixes(key, leftOut) }));
  }
  render(<Harness initial={detail} />);
  return userEvent.setup();
}

export function currentTitle(): string | null {
  return document.querySelector("[aria-current='true']")?.textContent ?? null;
}
