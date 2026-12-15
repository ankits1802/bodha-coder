import { finding } from "./fixtures";

export const LOWER = finding({ kind: "em", key: "em", action: "lower", code_before: "99215", code_after: "99213", choice: "accept", allowed: ["accept", "keep"], departing_choices: ["keep"], amount_change: -96.4 });
export const ADD_ON = finding({ kind: "code_review", key: "addon:96127", action: "add", code_before: null, code_after: "96127", choice: "accept", allowed: ["accept", "keep"], amount_change: 4.62 });
export const NEW_DX = finding({ key: "dx:E11.65", action: "add", code_before: null, code_after: "E11.65", choice: "add", allowed: ["add", "skip"], amount_change: 0 });
export const UNCONFIRMED = finding({ key: "dx:R69", action: "review", code_before: "R69", allowed: ["keep"] });
export const NO_REASON = finding({ kind: "modifier", key: "mod:25", action: "remove", code_before: "99213", choice: "keep", allowed: ["accept", "keep"], override_needed: true, amount_change: 0 });
export const SUPPORTED = finding({});
export const MATCHES = finding({ kind: "em", key: "em-office", action: "keep", code_before: "99213", allowed: ["keep"] });
export const QUERY = finding({ kind: "cdi_query", key: "cdiq-1", action: "ask", code_before: null, choice: "ask", allowed: ["ask", "skip"] });
export const SUSPECTED = finding({ key: "hcc:18", action: "add", code_before: null, code_after: "E11.9", choice: "add", allowed: ["add", "skip"] });
export const CRITICAL = finding({ kind: "audit_risk", key: "risk-1", action: "info", code_before: null, severity: "Critical", title: "Cloned exam" });
export const MEDIUM = finding({ kind: "audit_risk", key: "risk-2", action: "info", code_before: null, severity: "Medium", title: "Thin history" });
export const GAP = finding({ kind: "cdi_gap", key: "gap-1", action: "info", code_before: null, code_after: "E11.65", detail: { suggested_text: "Type 2 diabetes with hyperglycemia" } });
export const LOOSE_GAP = finding({ kind: "cdi_gap", key: "gap-2", action: "info", code_before: null, code_after: "J45.40" });
export const AUDIT_NOTE = finding({ kind: "audit_finding", key: "finding:0", action: "info", code_before: null });

export const REMOVAL = finding({ key: "dx:E11.9", action: "remove", code_before: "E11.9", code_after: null, title: "Type 2 diabetes without complications", choice: "accept", allowed: ["accept", "keep"], departing_choices: ["keep"], amount_change: 0 });
export const NOTE_CODE = finding({ kind: "code_review", key: "note_code", action: "review", code_before: null, code_after: null, title: "Note documents 99214; claim bills 99213", allowed: ["keep"] });
export const DOCUMENTED = finding({ key: "dx:I10", action: "add", code_before: null, code_after: "I10", title: "Essential hypertension", choice: "add", allowed: ["add", "skip"] });
export const MISMATCH = [LOWER, REMOVAL, NOTE_CODE, DOCUMENTED];

export const ALL = [SUPPORTED, AUDIT_NOTE, MEDIUM, QUERY, NEW_DX, LOOSE_GAP, ADD_ON, SUSPECTED, MATCHES, LOWER, GAP, CRITICAL, UNCONFIRMED, NO_REASON];
