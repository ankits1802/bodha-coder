"use client";

import { useState } from "react";
import { Button } from "@/components/ui/Button";
import type { SampleResult } from "@/lib/api/types";
import { SAMPLE_CHECK_TEXT } from "./strings";

interface SampleCheckButtonsProps {
  name: string;
  pending: boolean;
  onCheck: (result: SampleResult) => void;
}

export function SampleCheckButtons({ name, pending, onCheck }: SampleCheckButtonsProps) {
  const [chosen, setChosen] = useState<SampleResult | null>(null);

  function check(result: SampleResult): void {
    if (pending) return;
    setChosen(result);
    onCheck(result);
  }

  return (
    <span className="flex gap-2">
      <Button size="sm" aria-label={SAMPLE_CHECK_TEXT.rightFor(name)} pending={pending && chosen === "agreed"} onClick={() => check("agreed")}>
        {SAMPLE_CHECK_TEXT.right}
      </Button>
      <Button size="sm" variant="plain" aria-label={SAMPLE_CHECK_TEXT.wrongFor(name)} pending={pending && chosen === "changed"} onClick={() => check("changed")}>
        {SAMPLE_CHECK_TEXT.wrong}
      </Button>
    </span>
  );
}
