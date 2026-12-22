import { Button } from "@/components/ui/Button";
import { ButtonLink } from "@/components/ui/ButtonLink";
import { CLEARED_FILTERS, filtersOn } from "../queueFilterFields";
import { QUEUE_TEXT } from "../strings";
import type { QueueFilters } from "../useQueueFilters";

interface EmptyQueueActionProps {
  filters: QueueFilters;
  canUpload: boolean;
  primary: boolean;
}

export function EmptyQueueAction({ filters, canUpload, primary }: EmptyQueueActionProps) {
  if (filtersOn(filters) > 0 || filters.search !== "") {
    const clear = () => {
      filters.find("");
      filters.update(CLEARED_FILTERS);
    };
    return <Button onClick={clear}>{QUEUE_TEXT.filters.clear}</Button>;
  }
  if (!canUpload) return null;
  return (
    <ButtonLink href="/upload" variant={primary ? "primary" : "secondary"}>
      {QUEUE_TEXT.upload}
    </ButtonLink>
  );
}
