import Link from "next/link";
import { SHARED_TEXT } from "@/components/shared/strings";
import { StatusDot } from "@/components/ui/StatusDot";
import type { NoteProject } from "@/lib/api/types";
import { auditPath } from "@/lib/paths";

export function AuditLine({ project }: { project: NoteProject }) {
  return (
    <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
      <StatusDot tone="neutral">{SHARED_TEXT.audit.notContacted}</StatusDot>{" "}
      <Link href={auditPath(project.id)} className="text-subhead text-secondary hover:underline">
        {project.name}
      </Link>
    </span>
  );
}
