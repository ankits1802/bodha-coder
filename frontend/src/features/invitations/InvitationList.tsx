import { Button } from "@/components/ui/Button";
import type { Invitation } from "@/lib/api/types";
import { ROLE_LABELS } from "@/lib/labels";
import { INVITATION_TEXT } from "./strings";

interface InvitationListProps {
  invitations: Invitation[];
  busyId: string | null;
  onAccept: (invitation: Invitation) => void;
  onDecline: (invitation: Invitation) => void;
}

export function InvitationList({ invitations, busyId, onAccept, onDecline }: InvitationListProps) {
  const words = INVITATION_TEXT;
  return (
    <ul aria-label={words.listLabel} className="m-0 list-none p-0">
      {invitations.map((invitation) => (
        <li
          key={invitation.practice_id}
          className="flex min-h-13 flex-wrap items-center justify-between gap-3 border-t border-hairline px-4.5 py-2 text-body"
        >
          <span className="flex min-w-0 flex-col">
            <span className="truncate">{invitation.practice_name}</span>
            <span className="text-footnote text-secondary">{ROLE_LABELS[invitation.role]}</span>
          </span>
          <span className="flex items-center gap-2">
            <Button
              size="sm"
              disabled={busyId !== null}
              pending={busyId === invitation.practice_id}
              aria-label={words.acceptFor(invitation.practice_name)}
              onClick={() => onAccept(invitation)}
            >
              {words.accept}
            </Button>
            <Button
              size="sm"
              variant="plain"
              disabled={busyId !== null}
              aria-label={words.declineFor(invitation.practice_name)}
              onClick={() => onDecline(invitation)}
            >
              {words.decline}
            </Button>
          </span>
        </li>
      ))}
    </ul>
  );
}
