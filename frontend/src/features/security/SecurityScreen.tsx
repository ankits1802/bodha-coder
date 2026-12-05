"use client";

import { PageHeader } from "@/components/ui/PageHeader";
import { isOrganizationOnly } from "@/lib/roles";
import { useSession } from "@/lib/session/useSession";
import { AppearancePanel } from "./AppearancePanel";
import { DevicesPanel } from "./DevicesPanel";
import { DigestPreferencePanel } from "./DigestPreferencePanel";
import { PracticesPanel } from "./PracticesPanel";
import { RecoveryCodesPanel } from "./RecoveryCodesPanel";
import { SignaturePanel } from "./SignaturePanel";
import { SECURITY_TEXT } from "./strings";

export function SecurityScreen() {
  const { user } = useSession();
  return (
    <>
      <PageHeader title={SECURITY_TEXT.accountTitle} />
      {user && !isOrganizationOnly(user) ? <PracticesPanel user={user} /> : null}
      <SignaturePanel />
      <DevicesPanel />
      <RecoveryCodesPanel />
      <AppearancePanel />
      <DigestPreferencePanel />
    </>
  );
}
