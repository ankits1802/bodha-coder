"use client";

import Link from "next/link";
import { SHARED_TEXT } from "@/components/shared/strings";
import { StatusDot } from "@/components/ui/StatusDot";
import type { NoteProject } from "@/lib/api/types";
import { auditPath, projectQueuePath } from "@/lib/paths";
import { canReach } from "@/lib/roles";
import { useSession } from "@/lib/session/useSession";

export function AuditLine({ project }: { project: NoteProject }) {
  const { user } = useSession();
  const href = canReach(user, "audit") ? auditPath(project.id) : projectQueuePath(project.id);
  return (
    <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
      <StatusDot tone="neutral">{SHARED_TEXT.audit.notContacted}</StatusDot>{" "}
      <Link href={href} className="text-subhead text-secondary hover:underline">
        {project.name}
      </Link>
    </span>
  );
}
