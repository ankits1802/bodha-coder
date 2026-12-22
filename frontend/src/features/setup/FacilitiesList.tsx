import { Button } from "@/components/ui/Button";
import type { Facility } from "@/lib/api/types";
import { facilityAddress } from "./facilityForm";
import { FACILITY_TEXT } from "./strings";

interface FacilitiesListProps {
  facilities: Facility[];
  placeNames: Map<string, string>;
  onEdit: (facility: Facility) => void;
  onRemove: (facility: Facility) => void;
}

export function FacilitiesList({ facilities, placeNames, onEdit, onRemove }: FacilitiesListProps) {
  const words = FACILITY_TEXT;
  return (
    <ul className="m-0 list-none p-0">
      {facilities.map((facility) => (
        <li key={facility.id} className="flex flex-wrap items-center gap-x-5 gap-y-2 border-t border-hairline px-inset py-3.5">
          <div className="min-w-0 flex-[1_1_16rem]">
            <div className="text-body-lg font-semibold">{facility.name}</div>
            <div className="text-secondary">{facilityAddress(facility)}</div>
          </div>
          <div className="flex-[0_1_12rem]">{words.kind(placeNames.get(facility.place_code) ?? "", facility.place_code)}</div>
          <div className={`flex-[0_1_7rem] tabular-nums ${facility.npi ? "" : "text-warn-text"}`}>{facility.npi ?? words.addNpi}</div>
          <div className="flex gap-1">
            <Button variant="plain" size="sm" aria-label={words.editFor(facility.name)} onClick={() => onEdit(facility)}>
              {words.edit}
            </Button>
            <Button variant="plain" size="sm" aria-label={words.removeFor(facility.name)} onClick={() => onRemove(facility)}>
              {words.remove}
            </Button>
          </div>
        </li>
      ))}
    </ul>
  );
}
