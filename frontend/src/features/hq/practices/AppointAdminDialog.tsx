"use client";

import { appointAdmin } from "@/lib/api/hq";
import type { HqPractice } from "@/lib/api/types";
import { AdminInviteDialog } from "../AdminInviteDialog";
import { HQ_TEXT } from "../strings";

interface AppointAdminDialogProps {
  practice: HqPractice;
  onClose: () => void;
  onAppointed: () => void;
}

export function AppointAdminDialog({ practice, onClose, onAppointed }: AppointAdminDialogProps) {
  return (
    <AdminInviteDialog
      title={HQ_TEXT.practices.appoint.title(practice.name)}
      formId="appoint-admin"
      appoint={(appointment) => appointAdmin(practice.id, appointment)}
      onClose={onClose}
      onAppointed={onAppointed}
    />
  );
}
