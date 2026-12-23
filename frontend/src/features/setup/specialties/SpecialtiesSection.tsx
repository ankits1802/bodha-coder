"use client";

import { mayLeave } from "@/components/shared/leave-guard/leaveGuard";
import { RemoteView } from "@/components/ui/RemoteView";
import { useQueryParams } from "@/hooks/useQueryParams";
import { useRemote } from "@/hooks/useRemote";
import { getSpecialtySummaries } from "@/lib/api/specialtyLists";
import { SpecialtyDetail } from "./SpecialtyDetail";
import { firstShown } from "./specialtyDraft";
import { SpecialtyPicker } from "./SpecialtyPicker";
import { SPECIALTY_TEXT } from "./strings";

const REMOTE_TEXT = { loading: SPECIALTY_TEXT.loading, empty: SPECIALTY_TEXT.empty, retry: SPECIALTY_TEXT.retry };
const SPECIALTY_PARAM = "specialty";
const PROVIDER_PARAM = "for";

export function SpecialtiesSection() {
  const remote = useRemote("specialty-lists", getSpecialtySummaries);
  const query = useQueryParams();
  return (
    <RemoteView state={remote.state} text={REMOTE_TEXT} isEmpty={(data) => data.length === 0} onRetry={remote.reload}>
      {(specialties) => {
        const selected = firstShown(specialties, query.get(SPECIALTY_PARAM));
        if (selected === null) return null;
        return (
          <div className="flex flex-wrap items-start gap-5">
            <SpecialtyPicker
              specialties={specialties}
              selected={selected}
              onSelect={(key) => {
                if (key !== selected && mayLeave()) query.update({ [SPECIALTY_PARAM]: key, [PROVIDER_PARAM]: null });
              }}
            />
            <SpecialtyDetail
              specialty={selected}
              providerId={query.get(PROVIDER_PARAM)}
              onScope={(providerId) => query.update({ [PROVIDER_PARAM]: providerId })}
              onChanged={remote.reload}
            />
          </div>
        );
      }}
    </RemoteView>
  );
}
