import { Button } from "@/components/ui/Button";
import { ButtonLink } from "@/components/ui/ButtonLink";
import type { ProjectRef } from "@/lib/api/types";
import { formatCount } from "@/lib/format";
import { auditPath } from "@/lib/paths";
import { QUEUE_TEXT } from "../strings";

interface QueueHeaderActionsProps {
  project: ProjectRef | null;
  failed: number;
  retrying: boolean;
  onRetry: () => void;
  nextHref: string | null;
  approvable: number;
  approving: boolean;
  onApprove: () => void;
  selecting: boolean;
}

export function QueueHeaderActions({ project, failed, retrying, onRetry, nextHref, approvable, approving, onApprove, selecting }: QueueHeaderActionsProps) {
  const count = formatCount(approvable);
  return (
    <>
      {project ? (
        <ButtonLink href={auditPath(project.id)} variant="plain" size="sm">
          {project.name}
        </ButtonLink>
      ) : null}
      {failed > 0 ? (
        <Button onClick={onRetry} pending={retrying}>
          {QUEUE_TEXT.readAgain(formatCount(failed))}
        </Button>
      ) : null}
      {nextHref ? <ButtonLink href={nextHref}>{QUEUE_TEXT.reviewNext}</ButtonLink> : null}
      {approvable > 0 ? (
        <Button variant={selecting ? "secondary" : "primary"} pending={approving} onClick={onApprove}>
          {project ? QUEUE_TEXT.confirmAll(count, approvable) : QUEUE_TEXT.approveAll(count)}
        </Button>
      ) : null}
    </>
  );
}
