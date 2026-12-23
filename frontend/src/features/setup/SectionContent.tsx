import { EmailIntake } from "@/components/shared/intake/EmailIntake";
import { IntakeSettings } from "@/components/shared/intake/IntakeSettings";
import type { PracticeSetup } from "@/lib/api/types";
import type { SetupOpen } from "@/lib/paths";
import { ChargesPanel } from "./ChargesPanel";
import { ChecksPanel } from "./ChecksPanel";
import { ClearinghouseSection } from "./ClearinghouseSection";
import { EhrConnectionPanel } from "./ehr/EhrConnectionPanel";
import { FacilitiesSection } from "./FacilitiesSection";
import { MipsSection } from "./MipsSection";
import { PayersPanel } from "./PayersPanel";
import { PracticeRulesSection } from "./PracticeRulesSection";
import { ProvidersSection } from "./ProvidersSection";
import { RepeatVisitsPanel } from "./RepeatVisitsPanel";
import { ReviewSettingsPanel } from "./ReviewSettingsPanel";
import { SectionForm } from "./SectionForm";
import { SpecialtiesSection } from "./specialties/SpecialtiesSection";
import type { SetupNavKey } from "./strings";

interface SectionContentProps {
  navKey: SetupNavKey;
  setup: PracticeSetup;
  open: SetupOpen | null;
  onOpened: () => void;
  onSaved: () => void;
  onSectionSaved: () => void;
}

function PayersSection({ setup, open, onOpened, onSaved, onSectionSaved }: Omit<SectionContentProps, "navKey">) {
  const section = setup.sections.payers;
  return (
    <>
      <PayersPanel payers={setup.payers} addOnArrival={open === "addPayer"} onArrived={onOpened} onChanged={onSaved} />
      <SectionForm sectionKey="payers" section={section} onSaved={onSectionSaved} />
    </>
  );
}

export function SectionContent(props: SectionContentProps) {
  const { navKey, setup, open, onOpened, onSaved, onSectionSaved } = props;
  if (navKey === "mips") return <MipsSection />;
  if (navKey === "facilities") return <FacilitiesSection />;
  if (navKey === "clearinghouse") return <ClearinghouseSection />;
  if (navKey === "ehr") return <EhrConnectionPanel />;
  if (navKey === "rules") return <PracticeRulesSection />;
  if (navKey === "specialties") return <SpecialtiesSection />;
  if (navKey === "intake") {
    return (
      <>
        <EmailIntake />
        <IntakeSettings />
      </>
    );
  }
  if (navKey === "checks") {
    return (
      <>
        <ChecksPanel checks={setup.checks} onSaved={onSaved} />
        <ReviewSettingsPanel settings={setup.review} coders={setup.coders} onSaved={onSaved} />
        <RepeatVisitsPanel />
      </>
    );
  }
  if (navKey === "providers") {
    return <ProvidersSection missingNpi={setup.missing_npi} open={open} onOpened={onOpened} onChanged={onSaved} />;
  }
  if (navKey === "payers") return <PayersSection {...props} />;
  if (navKey === "payments") {
    return (
      <>
        <ChargesPanel />
        <SectionForm sectionKey="payments" section={setup.sections.payments} onSaved={onSectionSaved} />
      </>
    );
  }
  const section = setup.sections[navKey];
  return section ? <SectionForm sectionKey={navKey} section={section} onSaved={onSectionSaved} /> : null;
}
