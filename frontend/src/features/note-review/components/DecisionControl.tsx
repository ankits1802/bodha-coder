"use client";

import { useRef, type ReactNode } from "react";
import { CheckMark } from "@/components/ui/CheckMark";
import { CrossMark } from "@/components/ui/CrossMark";
import { SegmentedControl, type Segment } from "@/components/ui/SegmentedControl";
import type { Choice, Finding } from "@/lib/api/types";
import { shownChoice } from "../decisionFlow";
import { choiceLabel } from "../findings";
import { REVIEW_TEXT } from "../strings";

export type DecisionLook = "segment" | "ask";

interface DecisionControlProps {
  finding: Finding;
  editable: boolean;
  busy: boolean;
  onChoose: (finding: Finding, choice: Choice) => void;
  onPicked?: (finding: Finding, choice: Choice) => void;
  look?: DecisionLook;
}

function askLabel(finding: Finding, choice: Choice): string {
  if (choice === "ask") return REVIEW_TEXT.asking.ask;
  return choice === "skip" ? REVIEW_TEXT.asking.skip : choiceLabel(finding, choice);
}

function askIcon(choice: Choice): ReactNode {
  return choice === "ask" ? <CheckMark size={13} className="flex-none" /> : <CrossMark size={11} className="flex-none" />;
}

function segmentsFor(finding: Finding, look: DecisionLook): Segment<Choice>[] {
  if (look === "segment") return finding.allowed.map((choice) => ({ value: choice, label: choiceLabel(finding, choice) }));
  return finding.allowed.map((choice) => ({ value: choice, label: askLabel(finding, choice), icon: askIcon(choice) }));
}

export function DecisionControl({ finding, editable, busy, onChoose, onPicked, look = "segment" }: DecisionControlProps) {
  const clicked = useRef(false);
  const value = shownChoice(finding);
  if (finding.allowed.length < 2) return null;
  if (!editable) {
    const label = look === "ask" ? askLabel(finding, finding.choice) : choiceLabel(finding, finding.choice);
    return <span className="text-subhead text-secondary">{label}</span>;
  }
  return (
    <div
      aria-busy={busy || undefined}
      onClickCapture={() => {
        clicked.current = true;
      }}
      onClick={() => {
        clicked.current = false;
      }}
    >
      <SegmentedControl
        label={REVIEW_TEXT.decisionLabel(finding.title)}
        value={value}
        orientation="horizontal"
        variant={look === "ask" ? "pill" : "segment"}
        segments={segmentsFor(finding, look)}
        onChange={(choice) => {
          const byClick = clicked.current;
          clicked.current = false;
          if (choice !== value) onChoose(finding, choice);
          if (byClick) onPicked?.(finding, choice);
        }}
      />
    </div>
  );
}
