"use client";

import { useLeaveGuard } from "@/components/shared/leave-guard/useLeaveGuard";
import { RemoteView } from "@/components/ui/RemoteView";
import { useRemote } from "@/hooks/useRemote";
import { getSpecialtyList } from "@/lib/api/specialtyLists";
import type { SpecialtyList } from "@/lib/api/types";
import { CodesPanel } from "./CodesPanel";
import { ListRules } from "./ListRules";
import { draftOf } from "./specialtyDraft";
import { SpecialtyHeader } from "./SpecialtyHeader";
import { SPECIALTY_TEXT } from "./strings";
import { useSpecialtyEditing } from "./useSpecialtyEditing";

const REMOTE_TEXT = { loading: SPECIALTY_TEXT.loadingList, empty: SPECIALTY_TEXT.empty, retry: SPECIALTY_TEXT.retry };

interface EditorProps {
  list: SpecialtyList;
  onScope: (providerId: string | null) => void;
  onChanged: (list: SpecialtyList) => void;
  onReload: () => void;
}

function SpecialtyEditor({ list, onScope, onChanged, onReload }: EditorProps) {
  const editing = useSpecialtyEditing(list, { onChanged, onReload });
  useLeaveGuard(editing.changed ? SPECIALTY_TEXT.leave : null);
  const shown = editing.draft ?? draftOf(list);
  return (
    <>
      <SpecialtyHeader list={list} editing={editing} onScope={onScope} />
      <CodesPanel codes={shown.codes} editing={editing.open} onAdd={editing.addCodes} onRemove={editing.removeCode} onUnfinished={editing.markUnfinished} />
      <ListRules rules={shown.rules} editing={editing} />
    </>
  );
}

interface SpecialtyDetailProps {
  specialty: string;
  providerId: string | null;
  onScope: (providerId: string | null) => void;
  onChanged: () => void;
}

export function SpecialtyDetail({ specialty, providerId, onScope, onChanged }: SpecialtyDetailProps) {
  const remote = useRemote(`specialty-list:${specialty}:${providerId ?? ""}`, () => getSpecialtyList(specialty, providerId));
  return (
    <div className="flex min-w-0 flex-[999_1_24rem] flex-col gap-5">
      <RemoteView state={remote.state} text={REMOTE_TEXT} onRetry={remote.reload}>
        {(list) => (
          <SpecialtyEditor
            key={`${list.key}:${list.provider_id ?? ""}`}
            list={list}
            onScope={onScope}
            onChanged={(saved) => {
              remote.replace(saved);
              onChanged();
            }}
            onReload={() => {
              remote.reload();
              onChanged();
            }}
          />
        )}
      </RemoteView>
    </div>
  );
}
