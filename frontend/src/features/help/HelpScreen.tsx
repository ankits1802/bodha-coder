"use client";

import { AreaGuard } from "@/components/shared/AreaGuard";
import { SCOPE_ORDER } from "@/components/shared/shortcuts/registry";
import { ShortcutList } from "@/components/shared/shortcuts/ShortcutList";
import { startTour } from "@/components/shared/tour/startTour";
import { TOUR_TEXT } from "@/components/shared/tour/strings";
import { Button } from "@/components/ui/Button";
import { Disclosure } from "@/components/ui/Disclosure";
import { PageHeader } from "@/components/ui/PageHeader";
import { Panel } from "@/components/ui/Panel";
import type { Role } from "@/lib/api/types";
import { useSession } from "@/lib/session/useSession";
import { helpSectionsFor } from "./helpSections";
import { HELP_TEXT, type HelpSectionKey } from "./strings";

function HelpSection({ section, role }: { section: HelpSectionKey; role: Role }) {
  const words = HELP_TEXT.sections[section];
  return (
    <Disclosure title={words.title} heading="h2" className="first:border-t-0">
      {words.paragraphs.map((paragraph) => (
        <p key={paragraph} className="m-0 max-w-prose text-body text-label">
          {paragraph}
        </p>
      ))}
      {section === "shortcuts" ? <ShortcutList scopes={SCOPE_ORDER} role={role} /> : null}
    </Disclosure>
  );
}

export function HelpScreen() {
  const { user } = useSession();
  return (
    <AreaGuard area="help">
      <PageHeader title={HELP_TEXT.title} actions={<Button onClick={startTour}>{TOUR_TEXT.take}</Button>} />
      {user ? (
        <Panel aria-label={HELP_TEXT.title} className="px-3.5 py-1">
          {helpSectionsFor(user.role).map((section) => (
            <HelpSection key={section} section={section} role={user.role} />
          ))}
        </Panel>
      ) : null}
    </AreaGuard>
  );
}
