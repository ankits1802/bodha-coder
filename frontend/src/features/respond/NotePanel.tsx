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
    <Panel className="min-w-0">
      <details className="group">
        <summary className="cursor-pointer list-none px-5 py-3.5 font-sans text-body-lg font-semibold focus-visible:outline-2 focus-visible:outline-focus">
          {RESPOND_TEXT.yourNote}
        </summary>
        <article
          aria-label={RESPOND_TEXT.yourNote}
          className="flex flex-col gap-5 border-t border-hairline px-6.5 pt-5.5 pb-6.5 text-body-lg leading-relaxed"
        >
          <NoteTextList texts={byRevision(request.texts)} marks={providerMarks([request])} />
        </article>
      </details>
    </Panel>
  );
}
