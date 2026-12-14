import { Disclosure } from "@/components/ui/Disclosure";
import { Panel } from "@/components/ui/Panel";
import type { ProviderRequest } from "@/lib/api/types";
import { NoteTextList } from "./NoteTextList";
import { byRevision, providerMarks } from "./providerNote";
import { RESPOND_TEXT } from "./strings";

interface NotePanelProps {
  request: ProviderRequest;
}

export function NotePanel({ request }: NotePanelProps) {
  return (
    <Panel className="min-w-0 px-inset">
      <Disclosure title={<span className="font-semibold">{RESPOND_TEXT.yourNote}</span>} heading="h3" className="first:border-t-0">
        <article aria-label={RESPOND_TEXT.yourNote} className="flex flex-col gap-5 px-1.5 pt-1 text-body-lg leading-relaxed">
          <NoteTextList texts={byRevision(request.texts)} marks={providerMarks([request])} />
        </article>
      </Disclosure>
    </Panel>
  );
}
