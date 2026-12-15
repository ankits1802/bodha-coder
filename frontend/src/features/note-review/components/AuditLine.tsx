"use client";

import Link from "next/link";
import { SHARED_TEXT } from "@/components/shared/strings";
import { StatusDot } from "@/components/ui/StatusDot";
import type { NoteProject } from "@/lib/api/types";
import { auditPath, projectQueuePath } from "@/lib/paths";
import { canReach, type SessionUser } from "@/lib/roles";
import { useSession } from "@/lib/session/useSession";

const NAME_STYLE = "text-subhead text-secondary";

function projectHref(user: SessionUser | null | undefined, projectId: string): string | null {
  if (canReach(user, "audit")) return auditPath(projectId);
  return canReach(user, "auditReview") ? projectQueuePath(projectId) : null;
}

export function AuditLine({ project }: { project: NoteProject }) {
  const { user } = useSession();
  const href = projectHref(user, project.id);
  return (
    <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
      <StatusDot tone="neutral">{SHARED_TEXT.audit.notContacted}</StatusDot>{" "}
      {href ? (
        <Link href={href} className={`${NAME_STYLE} hover:underline`}>
          {project.name}
        </Link>
      ) : (
        <span className={NAME_STYLE}>{project.name}</span>
      )}
    </span>
  );
}
