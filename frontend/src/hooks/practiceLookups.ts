"use client";

import { getPayers } from "@/lib/api/notes";
import type { PayerOption, Provider, SpecialtyOption } from "@/lib/api/types";
import { getProviders, getSpecialties } from "@/lib/api/uploads";
import { forgetRemote, LOOKUP_SECONDS } from "./remoteCache";
import { useRemote, type Remote } from "./useRemote";

const PAYERS_KEY = "practice-payers";
const SPECIALTIES_KEY = "specialties";
const PROVIDERS_KEY = "practice-providers";

export function usePayerList(): Remote<PayerOption[]> {
  return useRemote(PAYERS_KEY, getPayers, LOOKUP_SECONDS);
}

export function useProviderList(): Remote<Provider[]> {
  return useRemote(PROVIDERS_KEY, getProviders, LOOKUP_SECONDS);
}

export function useSpecialtyList(): Remote<SpecialtyOption[]> {
  return useRemote(SPECIALTIES_KEY, getSpecialties, LOOKUP_SECONDS);
}

export function forgetPracticeLookups(): void {
  forgetRemote(PAYERS_KEY);
  forgetRemote(PROVIDERS_KEY);
}
