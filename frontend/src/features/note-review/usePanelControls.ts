"use client";

import { useState } from "react";
import type { Choice, Finding } from "@/lib/api/types";
import type { DecisionProps } from "./components/DecidableRow";
import type { QuestionToolsProps } from "./components/QuestionTools";
import { departsWith } from "./overrideReasons";
import type { ReviewPermissions } from "./permissions";
import { REVIEW_TEXT } from "./strings";
import type { Decisions } from "./useDecisions";
import type { FindingFocus } from "./useFindingFocus";
import type { OverridePrompt } from "./useOverridePrompt";
import type { ReviewActions } from "./useReviewActions";

export function decisionProps(permissions: ReviewPermissions, decisions: Decisions, prompt: OverridePrompt, focus: FindingFocus): DecisionProps {
  return {
    editable: permissions.decide,
    savingKey: decisions.savingKey,
    currentKey: focus.currentKey,
    onChoose: prompt.request,
    onPicked: (finding: Finding, choice: Choice) => {
      if (!departsWith(finding, choice)) focus.moveAfter(finding.key);
    },
    prompt: {
      ...prompt,
      confirm: (override) => {
        const finding = prompt.pending?.finding;
        prompt.confirm(override);
        if (finding) focus.moveAfter(finding.key);
      },
    },
  };
}

export function useQuestionControls(actions: ReviewActions, permissions: ReviewPermissions, onAsk: (() => void) | null): QuestionToolsProps {
  const [reminded, setReminded] = useState(false);

  async function remind(requestId: string, extend: boolean): Promise<void> {
    setReminded((await actions.remind(requestId, extend)).ok);
  }

  return {
    onAsk,
    requests: {
      canManage: () => permissions.remind,
      canAskAgain: permissions.askAgain,
      remind: (requestId: string, extend: boolean) => void remind(requestId, extend),
      remindPending: actions.remindPending,
      remindMessage: actions.remindError ?? (reminded ? REVIEW_TEXT.questions.reminded : null),
      cancel: (requestId: string) => void actions.cancelRequest(requestId),
      cancelPending: actions.cancelPending,
      askAgain: (requestId: string) => void actions.askAgain(requestId),
      askAgainPending: actions.askAgainPending,
    },
  };
}
