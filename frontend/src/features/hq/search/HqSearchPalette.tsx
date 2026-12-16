"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { closeOverlay } from "@/components/shared/overlays";
import { SearchCombobox } from "@/components/shared/search-dialog/SearchCombobox";
import { SearchDialog } from "@/components/shared/search-dialog/SearchDialog";
import { RemoteView } from "@/components/ui/RemoteView";
import { formatCount } from "@/lib/format";
import { canSearchPlatform } from "@/lib/roles";
import { useSession } from "@/lib/session/useSession";
import { HQ_TEXT } from "../strings";
import { searchOptions, type SearchOption } from "./hqSearchModel";
import { HqSearchList } from "./HqSearchList";
import { useHqSearch } from "./useHqSearch";

const words = HQ_TEXT.search;
const REMOTE_TEXT = { loading: words.searching, empty: words.empty, retry: HQ_TEXT.retry };

function SearchBox({ onOpen }: { onOpen: (option: SearchOption) => void }) {
  const [text, setText] = useState("");
  const search = useHqSearch(text);
  const state = search.remote.state;
  const options = search.ready && state.status === "success" ? searchOptions(state.data) : [];

  return (
    <SearchCombobox label={words.label} placeholder={words.placeholder} value={text} options={options} onChange={setText} onChoose={onOpen}>
      {(list) =>
        search.ready ? (
          <RemoteView
            state={state}
            text={REMOTE_TEXT}
            isEmpty={(data) => data.organizations.length + data.practices.length + data.people.length === 0}
            onRetry={search.remote.reload}
          >
            {(data) => (
              <>
                <HqSearchList listId={list.id} options={options} active={list.active} onActive={list.setActive} onOpen={onOpen} />
                {[data.organizations, data.practices, data.people].some((group) => group.length >= data.limit) ? (
                  <p className="m-0 text-caption text-secondary">{words.firstResults(formatCount(data.limit))}</p>
                ) : null}
              </>
            )}
          </RemoteView>
        ) : null
      }
    </SearchCombobox>
  );
}

export function HqSearchPalette() {
  const { user } = useSession();
  const router = useRouter();

  function choose(option: SearchOption): void {
    if (!option.href) return;
    closeOverlay();
    router.push(option.href);
  }

  return (
    <SearchDialog allowed={canSearchPlatform(user)} title={words.title} closeLabel={words.close}>
      <SearchBox onOpen={choose} />
    </SearchDialog>
  );
}
