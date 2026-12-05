export const SAMPLE_CHECK_TEXT = {
  right: "Bodha is right",
  wrong: "Not right",
  rightFor: (name: string) => `Bodha is right for ${name}`,
  wrongFor: (name: string) => `Not right for ${name}`,
  results: { agreed: "Checked: right", changed: "Checked: not right" },
} as const;
