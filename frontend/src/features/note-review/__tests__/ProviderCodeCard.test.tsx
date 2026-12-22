import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { BilledSource, CodeJson } from "@/lib/api/types";
import { ProviderCodeCard } from "../components/ProviderCodeCard";
import { finding, noteDetail } from "./fixtures";

const KEPT = finding({ kind: "em", key: "em", action: "keep", code_before: "99214", code_after: "99214" });
const LOWERED = finding({ kind: "em", key: "em", action: "lower", code_before: "99214", code_after: "99213" });
const ADD_VISIT = finding({ kind: "em", key: "em", action: "add", code_before: null, code_after: "99214" });
const NO_CODE = "No visit code on the upload or in the note";
const IN_NOTE = "The note states a visit code; read again";

function billedSet(codes: CodeJson[]) {
  return { kind: "billed", revision: 1, codes, reason: "upload", by: null, role: null, at: "2026-12-15T09:00:00Z", override_reason: null, override_note: null };
}

function renderCard(source: BilledSource, codes: CodeJson[], { inNote = false, em = KEPT } = {}) {
  const base = noteDetail([]);
  const detail = noteDetail([source === "none" ? ADD_VISIT : em], {
    note: { ...base.note, billed_source: source } as never,
    analysis: { code_in_note: inNote } as never,
    history: { ...base.history, code_sets: [billedSet(codes)] } as never,
  });
  render(<ProviderCodeCard detail={detail} onAdd={vi.fn()} />);
}

describe("The visit code card on To fix", () => {
  it("says the note states a visit code when reading again would take it", () => {
    renderCard("none", [], { inNote: true });
    expect(screen.getByText(IN_NOTE)).toBeInTheDocument();
    expect(screen.queryByText(NO_CODE)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add billed code" })).toBeInTheDocument();
  });

  it("says there is no visit code when neither the claim nor the note has one", () => {
    renderCard("none", [{ code: "I10", type: "ICD-10", modifiers: [] }]);
    expect(screen.getByText(NO_CODE)).toBeInTheDocument();
  });

  it("gives no warning for a claim that bills a procedure and no visit code", () => {
    renderCard("none", [{ code: "20610", type: "CPT", modifiers: [] }]);
    expect(screen.queryByText(NO_CODE)).not.toBeInTheDocument();
    expect(screen.queryByText(IN_NOTE)).not.toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "Visit Code" })).not.toBeInTheDocument();
  });

  it("captions a visit code a coder entered by hand apart from one from the upload or the note", () => {
    renderCard("edited", [{ code: "99214", type: "CPT", modifiers: [] }], { em: LOWERED });
    expect(screen.getByRole("group", { name: "Visit Code" })).toHaveTextContent("Coded by Provider99214Entered by a coder");
  });
});
