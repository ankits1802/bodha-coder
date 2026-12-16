"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { mayLeave } from "@/components/shared/leave-guard/leaveGuard";
import { closeOverlay } from "@/components/shared/overlays";
import { SearchCombobox } from "@/components/shared/search-dialog/SearchCombobox";
import { SearchDialog } from "@/components/shared/search-dialog/SearchDialog";
import { RemoteView } from "@/components/ui/RemoteView";
import type { NoteSummary } from "@/lib/api/types";
import { formatCount } from "@/lib/format";
import { notePath } from "@/lib/paths";
import { canSearch } from "@/lib/roles";
import { useSession } from "@/lib/session/useSession";
import { SearchPageLinks } from "./SearchPageLinks";
import { matchingPages } from "./searchPages";
import { SearchResultList } from "./SearchResultList";
import { SEARCH_TEXT } from "./strings";
import { useNoteSearch } from "./useNoteSearch";

const REMOTE_TEXT = { loading: SEARCH_TEXT.searching, empty: SEARCH_TEXT.empty, retry: SEARCH_TEXT.retry };

function SearchBox({ onOpen, onLeave }: { onOpen: (note: NoteSummary) => void; onLeave: () => void }) {
  const [text, setText] = useState("");
  const search = useNoteSearch(text);
  const state = search.remote.state;
  const items = search.ready && state.status === "success" ? state.data.items : [];

  return (
    <SearchCombobox label={SEARCH_TEXT.label} placeholder={SEARCH_TEXT.placeholder} value={text} options={items} onChange={setText} onChoose={onOpen}>
      {(list) => (
        <>
          <SearchPageLinks pages={matchingPages(text)} onOpen={onLeave} />
          {search.ready ? (
            <RemoteView state={state} text={REMOTE_TEXT} isEmpty={(data) => data.items.length === 0} onRetry={search.remote.reload}>
              {(data) => (
                <>
                  <SearchResultList listId={list.id} items={data.items} active={list.active} onActive={list.setActive} onOpen={onOpen} />
                  {data.items.length >= data.limit ? (
                    <p className="m-0 text-caption text-secondary">{SEARCH_TEXT.firstResults(formatCount(data.limit))}</p>
                  ) : null}
                </>
              )}
            </RemoteView>
          ) : null}
        </>
      )}
    </SearchCombobox>
  );
}

export function SearchPalette() {
  const { user } = useSession();
  const router = useRouter();
  const openNote = (note: NoteSummary) => {
    if (!mayLeave()) return;
    closeOverlay();
    router.push(notePath(note.id));
  };

  return (
    <SearchDialog allowed={canSearch(user)} title={SEARCH_TEXT.title} closeLabel={SEARCH_TEXT.close}>
      <SearchBox onOpen={openNote} onLeave={closeOverlay} />
    </SearchDialog>
  );
}
