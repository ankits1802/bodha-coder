"use client";

import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { SAMPLE_CHECK_TEXT } from "./strings";

interface SampleCheckButtonsProps {
  name: string;
  pending: boolean;
  onCheck: (agreed: boolean) => void;
}

export function SampleCheckButtons({ name, pending, onCheck }: SampleCheckButtonsProps) {
  const [chosen, setChosen] = useState<boolean | null>(null);

  function check(agreed: boolean): void {
    if (pending) return;
    setChosen(agreed);
    onCheck(agreed);
  }

  return (
    <span className="flex gap-2">
      <Button size="sm" aria-label={SAMPLE_CHECK_TEXT.rightFor(name)} pending={pending && chosen === true} onClick={() => check(true)}>
        {SAMPLE_CHECK_TEXT.right}
      </Button>
      <Button size="sm" variant="plain" aria-label={SAMPLE_CHECK_TEXT.wrongFor(name)} pending={pending && chosen === false} onClick={() => check(false)}>
        {SAMPLE_CHECK_TEXT.wrong}
      </Button>
    </span>
  );
}
