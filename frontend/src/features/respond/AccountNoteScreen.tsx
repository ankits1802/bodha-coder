"use client";

import { AreaGuard } from "@/components/shared/AreaGuard";
import { ButtonLink } from "@/components/ui/ButtonLink";
import { PageHeader } from "@/components/ui/PageHeader";
import { RemoteView } from "@/components/ui/RemoteView";
import { useRemote } from "@/hooks/useRemote";
import { getMyNote } from "@/lib/api/myNotes";
import type { ProviderRequests } from "@/lib/api/types";
import { MY_NOTES_PATH } from "@/lib/paths";
import { NoteBeside } from "./NoteBeside";
import { ACCOUNT_CHANNEL, type SessionHandle } from "./providerSession";
import { RequestSet } from "./RequestSet";
import { RESPOND_TEXT } from "./strings";

const REMOTE_TEXT = { loading: RESPOND_TEXT.loading, empty: RESPOND_TEXT.noteDone, retry: RESPOND_TEXT.retry };
const SIGNED_IN = () => undefined;

function NoteAndRequests({ noteId, data, session }: { noteId: string; data: ProviderRequests; session: SessionHandle }) {
  return (
    <div className="flex flex-wrap items-start gap-6">
      <NoteBeside noteId={noteId} requests={data.requests} session={session} />
      <div className="min-w-0 flex-[1_1_28rem]">
        <RequestSet data={data} session={session} note="beside" />
      </div>
    </div>
  );
}

function AccountNote({ noteId }: { noteId: string }) {
  const remote = useRemote(`my-note-${noteId}`, () => getMyNote(noteId));
  const session: SessionHandle = { channel: ACCOUNT_CHANNEL, onActivity: SIGNED_IN, reload: remote.reload };
  const data = remote.state.status === "success" ? remote.state.data : null;

  return (
    <div className="flex w-full flex-col gap-7">
      <PageHeader
        title={RESPOND_TEXT.noteTitle}
        subtitle={data?.practice_name}
        actions={
          <ButtonLink href={MY_NOTES_PATH} variant="plain" size="sm">
            {RESPOND_TEXT.backToNotes}
          </ButtonLink>
        }
      />
      <RemoteView panel state={remote.state} text={REMOTE_TEXT} isEmpty={(loaded) => loaded === null} onRetry={remote.reload}>
        {(loaded) => (loaded ? <NoteAndRequests noteId={noteId} data={loaded} session={session} /> : null)}
      </RemoteView>
    </div>
  );
}

export function AccountNoteScreen({ noteId }: { noteId: string }) {
  return (
    <AreaGuard area="myNotes">
      <AccountNote noteId={noteId} />
    </AreaGuard>
  );
}
