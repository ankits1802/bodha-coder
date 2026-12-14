"use client";

import { SHARED_TEXT } from "@/components/shared/strings";
import { Pager } from "@/components/ui/Pager";
import { RemoteView } from "@/components/ui/RemoteView";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { SegmentedControl } from "@/components/ui/SegmentedControl";
import { Select } from "@/components/ui/Select";
import { Table, Th } from "@/components/ui/Table";
import { RULE_TEXT } from "@/components/shared/project-rules/strings";
import { ruleTitle } from "@/components/shared/project-rules/ruleWords";
import type { AuditNotePage, ProjectRule } from "@/lib/api/types";
import { AUDIT_TEXT } from "../strings";
import { OUTCOMES, useAuditNotes } from "../useAuditNotes";
import { AuditNoteRow } from "./AuditNoteRow";

const words = AUDIT_TEXT.notes;
const ANY_CODE = "any";
const ANY_RULE = "any";
const REMOTE_TEXT = { loading: words.loading, empty: words.empty, retry: AUDIT_TEXT.retry };
const SEGMENTS = OUTCOMES.map((outcome) => ({ value: outcome, label: words.outcomes[outcome] }));

function NotesTable({ page, projectId }: { page: AuditNotePage; projectId: string }) {
  const columns = words.columns;
  return (
    <Table label={words.tableLabel} minWidth="xl">
      <thead>
        <tr>
          <Th>{columns.date}</Th>
          <Th>{columns.patient}</Th>
          <Th>{columns.billed}</Th>
          <Th>{columns.status}</Th>
          <Th>{columns.audited}</Th>
          <Th>{columns.bodha}</Th>
          <Th>{columns.coder}</Th>
          <Th className="text-right">{columns.revert}</Th>
          <Th>
            <span className="sr-only">{columns.details}</span>
          </Th>
        </tr>
      </thead>
      <tbody>
        {page.items.map((note) => (
          <AuditNoteRow key={note.id} note={note} projectId={projectId} />
        ))}
      </tbody>
    </Table>
  );
}

interface ProjectNotesProps {
  projectId: string;
  codes: string[];
  version: number;
  rules?: readonly ProjectRule[];
}

export function ProjectNotes({ projectId, codes, version, rules = [] }: ProjectNotesProps) {
  const { query, notes, choose } = useAuditNotes(projectId, version);
  const codeOptions = [{ value: ANY_CODE, label: words.anyCode }, ...codes.map((code) => ({ value: code, label: code }))];
  const approved = rules.filter((rule) => rule.status === "approved");
  const ruleOptions = [{ value: ANY_RULE, label: RULE_TEXT.anyRule }, ...approved.map((rule) => ({ value: rule.id, label: ruleTitle(rule) }))];
  const filters = (
    <div className="flex flex-wrap items-center gap-2.5">
      <SegmentedControl label={words.show} value={query.outcome} segments={SEGMENTS} onChange={(outcome) => choose({ outcome })} />
      <Select
        variant="filter"
        label={words.code}
        value={query.code ?? ANY_CODE}
        options={codeOptions}
        onChange={(value) => choose({ code: value === ANY_CODE ? null : value })}
      />
      {approved.length > 0 || query.rule ? (
        <Select
          variant="filter"
          label={RULE_TEXT.ruleFilter}
          value={query.rule ?? ANY_RULE}
          options={ruleOptions}
          onChange={(value) => choose({ rule: value === ANY_RULE ? null : value })}
        />
      ) : null}
    </div>
  );
  return (
    <section aria-labelledby="audit-notes" className="flex flex-col gap-3">
      <SectionHeader id="audit-notes" title={words.title} actions={filters} />
      <div className="overflow-hidden rounded-panel bg-surface shadow-panel">
        <RemoteView state={notes.state} text={REMOTE_TEXT} isEmpty={(page) => page.items.length === 0} onRetry={notes.reload}>
          {(page) => (
            <>
              <NotesTable page={page} projectId={projectId} />
              <div className="flex justify-end border-t border-separator px-4 py-3">
                <Pager
                  offset={page.offset}
                  pageSize={page.page_size}
                  shown={page.items.length}
                  total={page.total}
                  text={SHARED_TEXT.pager}
                  onOffset={(offset) => choose({ offset })}
                />
              </div>
            </>
          )}
        </RemoteView>
      </div>
    </section>
  );
}
