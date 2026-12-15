"use client";

import type { ReactNode } from "react";
import { fixRuns } from "@/components/shared/fixListing";
import { StatusDot } from "@/components/ui/StatusDot";
import type { FixGroup, FixItem, FixSection as Section } from "@/lib/api/types";
import { medicalNecessity, meatRows } from "../cdiView";
import { fixesIn, noteFixes } from "../fixChoices";
import { hasProviderNotes, providerNotes } from "../fixSections";
import { REVIEW_TEXT } from "../strings";
import type { ReviewTabProps } from "../tabProps";
import { FixRow } from "./FixRow";
import { FixSection } from "./FixSection";
import { MeatAmongQuestions } from "./MeatList";
import { ProviderNotesList } from "./ProviderNotesList";
import { QuestionCard } from "./QuestionCard";

function ItemList({ children }: { children: ReactNode }) {
  return <ul className="m-0 list-none border-b border-hairline p-0 [&>li:first-child>div]:border-t-0">{children}</ul>;
}

function ItemRun({ lead, children }: { lead: string | null; children: ReactNode }) {
  if (lead === null) return <ItemList>{children}</ItemList>;
  return (
    <div className="flex flex-col gap-1">
      <p className="m-0 px-1 text-body text-label">{lead}</p>
      <ItemList>{children}</ItemList>
    </div>
  );
}

function NecessityMet({ detail }: Pick<ReviewTabProps, "detail">) {
  const necessity = medicalNecessity(detail);
  if (!necessity?.met) return null;
  return (
    <FixSection section="necessity" aside={<StatusDot tone="ok">{REVIEW_TEXT.cdi.met}</StatusDot>}>
      {necessity.note ? <p className="m-0 text-body text-secondary">{necessity.note}</p> : null}
    </FixSection>
  );
}

function ItemsSection({ section, props }: { section: FixGroup; props: ReviewTabProps }) {
  const { detail, fixes, permissions } = props;
  const shown = fixesIn(noteFixes(detail), section);
  if (shown.length === 0) return section === "necessity" ? <NecessityMet detail={detail} /> : null;
  const row = (item: FixItem) => (
    <FixRow key={item.key} item={item} detail={detail} busy={fixes.savingKey === item.key} onToggle={permissions.ask ? () => fixes.toggle(item) : null} />
  );
  return (
    <FixSection section={section} aside={shown.length}>
      {fixRuns(shown, (item) => item.listing).map((run) => (
        <ItemRun key={run.items[0].key} lead={run.lead}>
          {run.items.map(row)}
        </ItemRun>
      ))}
    </FixSection>
  );
}

function NotesSection({ detail }: Pick<ReviewTabProps, "detail">) {
  const notes = providerNotes(detail);
  if (!hasProviderNotes(notes)) return null;
  const aside = notes.conditions.length > 0 ? REVIEW_TEXT.cdi.conditions(notes.conditions.length) : null;
  return (
    <FixSection section="notes" aside={aside}>
      <ProviderNotesList notes={notes} />
    </FixSection>
  );
}

function QuestionsSection({ detail, groups, decision }: ReviewTabProps) {
  const rows = groups.questions;
  const meat = meatRows(detail.findings);
  if (rows.length === 0 && meat.length === 0) return null;
  return (
    <FixSection section="questions" aside={rows.length > 0 ? rows.length : null}>
      <div className="flex flex-col gap-5">
        {meat.length > 0 ? <MeatAmongQuestions rows={meat} /> : null}
        {rows.length > 0 ? (
          <ItemList>
            {rows.map((row) => (
              <QuestionCard key={row.finding.key} finding={row.finding} decision={decision} texts={detail.texts} />
            ))}
          </ItemList>
        ) : null}
      </div>
    </FixSection>
  );
}

export function FixGroupFor({ section, props }: { section: Section; props: ReviewTabProps }) {
  if (section === "notes") return <NotesSection detail={props.detail} />;
  if (section === "questions") return <QuestionsSection {...props} />;
  return <ItemsSection section={section} props={props} />;
}
