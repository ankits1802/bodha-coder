"use client";

import { addOrganizationAdmin } from "@/lib/api/hqOrganizations";
import { AdminInviteDialog } from "../AdminInviteDialog";
import { HQ_TEXT } from "../strings";

interface AddOrganizationAdminDialogProps {
  organization: { id: string; name: string };
  onClose: () => void;
  onAdded: (email: string) => void;
}

export function AddOrganizationAdminDialog({ organization, onClose, onAdded }: AddOrganizationAdminDialogProps) {
  return (
    <AdminInviteDialog
      title={HQ_TEXT.organization.admins.addTitle(organization.name)}
      formId="add-organization-admin"
      appoint={(appointment) => addOrganizationAdmin(organization.id, appointment)}
      onClose={onClose}
      onAppointed={(person) => onAdded(person.email)}
    />
  );
}
