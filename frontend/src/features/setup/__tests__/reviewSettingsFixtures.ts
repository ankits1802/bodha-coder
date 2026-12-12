import type { CoderOption, ReviewSettings } from "@/lib/api/types";

export const DEFAULTS: ReviewSettings = {
  ask_lower_acceptance: true,
  ask_raise_approval: false,
  count_multiple_morbidities: true,
  sample_percent_correct: 5,
  sample_percent_lower: 10,
  sample_pass_percent: 95,
  auto_assign: false,
  auto_assign_coders: [],
};

export const CODERS: CoderOption[] = [
  { id: "coder-avery", name: "Avery Lane" },
  { id: "coder-blake", name: "Blake Moss" },
];
