"use client";

import { SHARED_TEXT } from "@/components/shared/strings";
import { Pager } from "@/components/ui/Pager";
import { RemoteView } from "@/components/ui/RemoteView";
import { SegmentedControl } from "@/components/ui/SegmentedControl";
import { Select } from "@/components/ui/Select";
import { Table, Th } from "@/components/ui/Table";
import type { AuditNotePage } from "@/lib/api/types";
import { AUDIT_TEXT } from "../strings";
import { OUTCOMES, useAuditNotes } from "../useAuditNotes";
import { AuditNoteRow } from "./AuditNoteRow";

const words = AUDIT_TEXT.notes;
const ANY_CODE = "any";
const REMOTE_TEXT = { loading: words.loading, empty: words.empty, retry: AUDIT_TEXT.retry };
const SEGMENTS = OUTCOMES.map((outcome) => ({ value: outcome, label: words.outcomes[outcome] }));

function NotesTable({ page }: { page: AuditNotePage }) {
  const columns = words.columns;
  return (
    <Table label={words.tableLabel} minWidth="lg">
      <thead>
        <tr>
          <Th>{columns.date}</Th>
          <Th>{columns.patient}</Th>
          <Th>{columns.billed}</Th>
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
          <AuditNoteRow key={note.id} note={note} />
        ))}
      </tbody>
    </Table>
  );
}

interface ProjectNotesProps {
  projectId: string;
  codes: string[];
  version: number;
}

export function ProjectNotes({ projectId, codes, version }: ProjectNotesProps) {
  const { query, notes, choose } = useAuditNotes(projectId, version);
  const codeOptions = [{ value: ANY_CODE, label: words.anyCode }, ...codes.map((code) => ({ value: code, label: code }))];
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
    </div>
  );
  return (
    <section aria-labelledby="audit-notes" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="audit-notes" className="m-0 text-title3 font-semibold">
          {words.title}
        </h2>
        {filters}
      </div>
      <div className="overflow-hidden rounded-panel bg-surface shadow-panel">
        <RemoteView state={notes.state} text={REMOTE_TEXT} isEmpty={(page) => page.items.length === 0} onRetry={notes.reload}>
          {(page) => (
            <>
              <NotesTable page={page} />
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
