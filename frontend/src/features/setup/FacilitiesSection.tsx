"use client";

import { RemoteView } from "@/components/ui/RemoteView";
import { useRemote } from "@/hooks/useRemote";
import { getFacilities } from "@/lib/api/facilities";
import { getPlaces } from "@/lib/api/uploads";
import { FacilitiesPanel } from "./FacilitiesPanel";
import { LaboratoryPanel } from "./LaboratoryPanel";
import { FACILITY_TEXT } from "./strings";

const REMOTE_TEXT = { loading: FACILITY_TEXT.loading, empty: FACILITY_TEXT.empty, retry: FACILITY_TEXT.retry };

async function load() {
  const [view, places] = await Promise.all([getFacilities(), getPlaces()]);
  return { view, places };
}

export function FacilitiesSection() {
  const remote = useRemote("setup-facilities", load);
  return (
    <RemoteView state={remote.state} text={REMOTE_TEXT} onRetry={remote.reload}>
      {({ view, places }) => (
        <>
          <FacilitiesPanel view={view} places={places} onChanged={remote.reload} />
          <LaboratoryPanel cliaNumber={view.clia_number} onSaved={remote.reload} />
        </>
      )}
    </RemoteView>
  );
}
