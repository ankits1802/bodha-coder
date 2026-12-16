"use client";

import { useEffect, useState } from "react";
import { offsetFrom } from "@/components/ui/Pager";
import { useQueryParams, type QueryChanges } from "@/hooks/useQueryParams";
import type { AccessLogEntry, AccessLogFilters } from "@/lib/api/types";
import { isIsoDate } from "@/lib/dates";
import { SECURITY_TEXT } from "./strings";

type FilterKey = keyof Required<AccessLogFilters>;
export type ResolvedFilters = { [Key in FilterKey]: string | null } & { start: string; end: string };
type AddressKey = Exclude<FilterKey, PatientKey>;
type PatientKey = "patient" | "birth_date";
type PatientFilters = Pick<ResolvedFilters, PatientKey>;

export interface AccessLogView {
  filters: ResolvedFilters;
  offset: number;
  key: string;
  change: (changes: Partial<ResolvedFilters>) => void;
  turnTo: (offset: number) => void;
}

const LOG_PARAMS: Record<AddressKey, string> = {
  start: "start",
  end: "end",
  user_id: "user",
  action: "action",
  note_id: "note",
};
const ADDRESS_KEYS: readonly AddressKey[] = ["start", "end", "user_id", "action", "note_id"];
const PATIENT_KEYS: readonly PatientKey[] = ["patient", "birth_date"];
const LEGACY_PATIENT_PARAMS = ["patient", "born"] as const;
const NO_PATIENT: PatientFilters = { patient: null, birth_date: null };

function firstMatch(agent: string, table: readonly (readonly [string, string])[]): string | null {
  const found = table.find(([marker]) => agent.includes(marker));
  return found ? found[1] : null;
}

export function deviceOf(entry: Pick<AccessLogEntry, "ip" | "user_agent">): string {
  const words = SECURITY_TEXT.devices;
  const agent = entry.user_agent ?? "";
  const parts = [firstMatch(agent, words.systems), firstMatch(agent, words.browsers), entry.ip].filter(Boolean);
  return parts.length > 0 ? parts.join(" · ") : words.unknown;
}

function isAddressKey(key: string): key is AddressKey {
  return key in LOG_PARAMS;
}

function patientFilters(changes: Partial<ResolvedFilters>, kept: PatientFilters): PatientFilters {
  const patient = "patient" in changes ? changes.patient?.trim() || null : kept.patient;
  const born = "birth_date" in changes ? changes.birth_date : kept.birth_date;
  return { patient, birth_date: born && isIsoDate(born) ? born : null };
}

export function accessLogFilters(get: (name: string) => string | null, today: string, typed: PatientFilters = NO_PATIENT): ResolvedFilters {
  const day = (key: AddressKey): string | null => {
    const value = get(LOG_PARAMS[key]);
    return value && isIsoDate(value) ? value : null;
  };
  const text = (key: AddressKey): string | null => get(LOG_PARAMS[key])?.trim() || null;
  const start = day("start") ?? today;
  const end = day("end") ?? start;
  return {
    start,
    end: end < start ? start : end,
    user_id: text("user_id"),
    action: text("action"),
    note_id: text("note_id"),
    ...typed,
  };
}

export function filterChanges(changes: Partial<ResolvedFilters>): QueryChanges {
  const entries = Object.entries(changes).flatMap(([key, value]) => (isAddressKey(key) ? [[LOG_PARAMS[key], value?.trim() || null]] : []));
  return { ...Object.fromEntries(entries), offset: null };
}

function filtersKey(filters: ResolvedFilters, typed: number, offset: number): string {
  const shown = ADDRESS_KEYS.map((key) => filters[key] ?? "");
  return ["access-log", ...shown, `typed-${typed}`, String(offset)].join(":");
}

export function useAccessLogFilters(today: string): AccessLogView {
  const query = useQueryParams();
  const [typed, setTyped] = useState({ filters: NO_PATIENT, version: 0 });
  const filters = accessLogFilters(query.get, today, typed.filters);
  const offset = offsetFrom(query.get("offset"));
  const legacy = LEGACY_PATIENT_PARAMS.some((name) => query.get(name) !== null);
  const { update } = query;

  useEffect(() => {
    if (legacy) update(Object.fromEntries(LEGACY_PATIENT_PARAMS.map((name) => [name, null])));
  }, [legacy, update]);

  function change(changes: Partial<ResolvedFilters>): void {
    if (PATIENT_KEYS.some((key) => key in changes)) {
      setTyped((previous) => ({ filters: patientFilters(changes, previous.filters), version: previous.version + 1 }));
    }
    update(filterChanges(changes));
  }

  return {
    filters,
    offset,
    key: filtersKey(filters, typed.version, offset),
    change,
    turnTo: (next) => update({ offset: next > 0 ? String(next) : null }),
  };
}
