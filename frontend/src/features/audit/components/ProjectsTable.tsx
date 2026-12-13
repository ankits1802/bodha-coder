import Link from "next/link";
import { StatCell, StatGrid } from "@/components/ui/StatGrid";
import { StatusDot } from "@/components/ui/StatusDot";
import { Table, Td, Th, Tr } from "@/components/ui/Table";
import type { AuditProject, AuditProjects } from "@/lib/api/types";
import { formatCount, formatMoney } from "@/lib/format";
import { auditPath } from "@/lib/paths";
import { STATE_TONES, projectDates } from "../auditFacts";
import { AUDIT_TEXT } from "../strings";

const words = AUDIT_TEXT.table;
const NUMBER = "text-right tabular-nums";

export function ProjectTotals({ totals }: { totals: AuditProjects["totals"] }) {
  const labels = AUDIT_TEXT.totals;
  return (
    <StatGrid label={AUDIT_TEXT.totalsLabel}>
      <StatCell label={labels.projects} value={formatCount(totals.projects)} />
      <StatCell label={labels.read} value={formatCount(totals.read)} />
      <StatCell label={labels.higher} value={formatCount(totals.billed_higher)} />
      <StatCell label={labels.revert} value={formatMoney(totals.revert)} />
    </StatGrid>
  );
}

function ProjectRow({ project }: { project: AuditProject }) {
  const figures = project.figures;
  return (
    <Tr>
      <Td className="whitespace-nowrap">
        <Link href={auditPath(project.id)} className="font-semibold hover:underline">
          {project.name}
        </Link>
      </Td>
      <Td className="whitespace-nowrap">{project.provider_name}</Td>
      <Td className="whitespace-nowrap text-secondary">{projectDates(project)}</Td>
      <Td className={NUMBER}>{AUDIT_TEXT.readOf(figures.read, figures.total)}</Td>
      <Td className={NUMBER}>{formatCount(figures.billed_higher)}</Td>
      <Td className={NUMBER}>{formatMoney(figures.revert)}</Td>
      <Td>
        <StatusDot tone={STATE_TONES[project.state]}>{AUDIT_TEXT.states[project.state]}</StatusDot>
      </Td>
    </Tr>
  );
}

export function ProjectsTable({ projects }: { projects: AuditProject[] }) {
  return (
    <section aria-label={words.label} className="overflow-hidden rounded-panel bg-surface shadow-panel">
      <Table label={words.label} minWidth="lg">
        <thead>
          <tr>
            <Th>{words.project}</Th>
            <Th>{words.provider}</Th>
            <Th>{words.dates}</Th>
            <Th className="text-right">{words.read}</Th>
            <Th className="text-right">{words.higher}</Th>
            <Th className="text-right">{words.revert}</Th>
            <Th>{words.status}</Th>
          </tr>
        </thead>
        <tbody>
          {projects.map((project) => (
            <ProjectRow key={project.id} project={project} />
          ))}
        </tbody>
      </Table>
    </section>
  );
}
