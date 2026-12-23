"use client";

import { useState } from "react";
import { SignatureGateDialog } from "@/components/shared/signature/SignatureDialog";
import { useSignatureGate } from "@/components/shared/signature/useSignatureGate";
import { Button } from "@/components/ui/Button";
import { ButtonLink } from "@/components/ui/ButtonLink";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { useAction } from "@/hooks/useAction";
import { urlFor } from "@/lib/api/client";
import { decideCompliance } from "@/lib/api/notes";
import { complianceAskPath, notePath } from "@/lib/paths";
import { useSession } from "@/lib/session/useSession";
import type { CaseFacts } from "../complianceKinds";
import { COMPLIANCE_TEXT } from "../strings";
import { KeepDialog } from "./KeepDialog";

type CaseDecision = keyof typeof COMPLIANCE_TEXT.decided;

interface CaseActionsProps {
  noteId: string;
  facts: CaseFacts | null;
  claimVersion: string | null;
  canDecide: boolean;
  onDecided: (message: string) => void;
  onRefused?: () => void;
}

export function CaseActions({ noteId, facts, claimVersion, canDecide, onDecided, onRefused }: CaseActionsProps) {
  const gate = useSignatureGate();
  const decide = useAction(gate.gated(decideCompliance));
  const [keeping, setKeeping] = useState(false);
  const canAsk = useSession().user?.practice?.can_ask_providers === true;
  const changed = facts?.billed && facts.supported && facts.billed !== facts.supported;

  async function submit(decision: CaseDecision, reason: string | null): Promise<void> {
    const outcome = await decide.run(noteId, decision, reason, claimVersion);
    if (!outcome.ok) {
      onRefused?.();
      return;
    }
    setKeeping(false);
    onDecided(COMPLIANCE_TEXT.decided[decision]);
  }

  return (
    <div className="flex flex-col gap-3 border-t border-hairline bg-footer-panel px-inset py-3.5">
      {decide.error && !keeping ? <InlineAlert tone="bad">{decide.error}</InlineAlert> : null}
      <div className="flex flex-wrap items-center gap-2">
        <ButtonLink href={urlFor(notePath(noteId), { lane: "compliance" })} variant="plain">
          {COMPLIANCE_TEXT.openNote}
        </ButtonLink>
        <span className="flex-1" />
        {canDecide && facts ? (
          <>
            <Button variant="plain" disabled={decide.pending} onClick={() => setKeeping(true)}>
              {changed && facts.billed ? COMPLIANCE_TEXT.keep(facts.billed) : COMPLIANCE_TEXT.keepAsBilled}
            </Button>
            {canAsk ? <ButtonLink href={complianceAskPath(noteId)}>{COMPLIANCE_TEXT.askForAddendum}</ButtonLink> : null}
            <Button variant="primary" pending={decide.pending && !keeping} onClick={() => void submit("confirm", null)}>
              {changed && facts.supported ? COMPLIANCE_TEXT.confirm(facts.supported) : COMPLIANCE_TEXT.confirmClaim}
            </Button>
          </>
        ) : null}
      </div>
      <KeepDialog
        open={keeping}
        pending={decide.pending}
        error={keeping ? decide.error : null}
        onClose={() => setKeeping(false)}
        onKeep={(reason) => void submit("keep", reason)}
      />
      <SignatureGateDialog gate={gate} />
    </div>
  );
}
