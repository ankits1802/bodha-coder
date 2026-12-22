"use client";

import { useState } from "react";
import { ConfirmDialog } from "@/components/shared/ConfirmDialog";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { Panel, PanelHeader } from "@/components/ui/Panel";
import { useAction } from "@/hooks/useAction";
import { removeFacility } from "@/lib/api/facilities";
import type { FacilitiesView, Facility, Place } from "@/lib/api/types";
import { FacilitiesList } from "./FacilitiesList";
import { FacilityDialog } from "./FacilityDialog";
import { FACILITY_TEXT } from "./strings";

interface FacilitiesPanelProps {
  view: FacilitiesView;
  places: Place[];
  onChanged: () => void;
}

export function FacilitiesPanel({ view, places, onChanged }: FacilitiesPanelProps) {
  const [editing, setEditing] = useState<Facility | "new" | null>(null);
  const [removing, setRemoving] = useState<Facility | null>(null);
  const remove = useAction(removeFacility);
  const words = FACILITY_TEXT;

  async function confirmRemove(): Promise<void> {
    if (!removing) return;
    const outcome = await remove.run(removing.id);
    if (!outcome.ok) return;
    setRemoving(null);
    onChanged();
  }

  return (
    <Panel aria-label={words.title}>
      <PanelHeader
        title={words.title}
        actions={
          <Button variant="primary" size="sm" onClick={() => setEditing("new")}>
            {words.add}
          </Button>
        }
      />
      {view.facilities.length === 0 ? (
        <EmptyState title={words.empty} />
      ) : (
        <FacilitiesList
          facilities={view.facilities}
          placeNames={new Map(places.map((place) => [place.code, place.name]))}
          onEdit={setEditing}
          onRemove={(facility) => {
            remove.clearError();
            setRemoving(facility);
          }}
        />
      )}
      {editing !== null ? (
        <FacilityDialog
          facility={editing === "new" ? null : editing}
          places={places.filter((place) => view.place_codes.includes(place.code))}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            onChanged();
          }}
        />
      ) : null}
      <ConfirmDialog
        open={removing !== null}
        title={removing ? words.confirm.title(removing.name) : ""}
        confirmLabel={words.confirm.action}
        cancelLabel={words.confirm.cancel}
        destructive
        pending={remove.pending}
        error={remove.error}
        onConfirm={() => void confirmRemove()}
        onClose={() => setRemoving(null)}
      />
    </Panel>
  );
}
