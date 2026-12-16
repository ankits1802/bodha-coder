"use client";

import { useState } from "react";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { Panel, PanelHeader } from "@/components/ui/Panel";
import { useAction } from "@/hooks/useAction";
import { useRemote } from "@/hooks/useRemote";
import { refreshSession } from "@/lib/api/client";
import { acceptInvitation, declineInvitation, getInvitations, INVITATIONS_KEY } from "@/lib/api/invitations";
import type { Invitation } from "@/lib/api/types";
import { enterPractice } from "@/lib/session/practiceEntry";
import { signOut } from "@/lib/session/signOut";
import { InvitationList } from "./InvitationList";
import { INVITATION_TEXT } from "./strings";

async function decline(practiceId: string): Promise<void> {
  await declineInvitation(practiceId);
  if (!(await refreshSession())) await signOut();
}

export function InvitationsPanel() {
  const words = INVITATION_TEXT;
  const remote = useRemote(INVITATIONS_KEY, getInvitations);
  const accepting = useAction(acceptInvitation);
  const declining = useAction(decline);
  const [busyId, setBusyId] = useState<string | null>(null);
  const invitations = remote.state.status === "success" ? remote.state.data : [];
  const failure = accepting.error ?? declining.error ?? (remote.state.status === "error" ? remote.state.error : null);

  async function accept(invitation: Invitation): Promise<void> {
    setBusyId(invitation.practice_id);
    const outcome = await accepting.run(invitation.practice_id);
    if (outcome.ok) {
      enterPractice(outcome.value);
      return;
    }
    setBusyId(null);
  }

  async function refuse(invitation: Invitation): Promise<void> {
    setBusyId(invitation.practice_id);
    const outcome = await declining.run(invitation.practice_id);
    setBusyId(null);
    if (outcome.ok) remote.reload();
  }

  if (invitations.length === 0 && !failure) return null;
  return (
    <Panel aria-label={words.title} id="invitations" className="scroll-mt-6">
      <PanelHeader title={words.title} />
      {failure ? (
        <div className="px-4.5 pb-3">
          <InlineAlert tone="bad">{failure}</InlineAlert>
        </div>
      ) : null}
      {invitations.length > 0 ? (
        <InvitationList
          invitations={invitations}
          busyId={busyId}
          onAccept={(invitation) => void accept(invitation)}
          onDecline={(invitation) => void refuse(invitation)}
        />
      ) : null}
    </Panel>
  );
}
