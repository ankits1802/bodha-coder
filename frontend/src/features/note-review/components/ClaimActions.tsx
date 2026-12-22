"use client";

import { KeyHint } from "@/components/shared/shortcuts/KeyHint";
import type { ShortcutId } from "@/components/shared/shortcuts/registry";
import { Button } from "@/components/ui/Button";
import { MenuButton, type MenuItem } from "@/components/ui/MenuButton";
import type { NoteDetail } from "@/lib/api/types";
import type { ReviewPermissions } from "../permissions";
import { REVIEW_TEXT } from "../strings";
import { APPROVE_TARGET } from "../useFindingFocus";
import { claimedCode } from "../visitLevel";
import type { ReviewActions } from "../useReviewActions";

export interface ClaimActionsProps {
  detail: NoteDetail;
  permissions: ReviewPermissions;
  actions: ReviewActions;
  questionCount: number;
  onAsk: () => void;
  onFlag: () => void;
  onKeep: () => void;
}

const WORDS = REVIEW_TEXT.actions;
const WIDE_ONLY = "max-sm:hidden short:hidden";
const MAIN = "max-sm:h-auto max-sm:min-h-11 max-sm:w-full max-sm:rounded-full max-sm:px-2 max-sm:py-1.5 max-sm:whitespace-normal max-sm:leading-tight";

function WideHint({ shortcut, onPrimary }: { shortcut: ShortcutId; onPrimary: boolean }) {
  return (
    <span className={`${WIDE_ONLY} pointer-coarse:hidden`}>
      <KeyHint shortcut={shortcut} onPrimary={onPrimary} />
    </span>
  );
}

function askLabel(questionCount: number): string {
  return questionCount > 0 ? WORDS.askCount(questionCount) : WORDS.askForAddendum;
}

function AskButton({ onAsk, questionCount, className = "" }: Pick<ClaimActionsProps, "onAsk" | "questionCount"> & { className?: string }) {
  return (
    <Button variant="secondary" className={`${MAIN} ${className}`} onClick={onAsk}>
      {askLabel(questionCount)} <WideHint shortcut="askProvider" onPrimary={false} />
    </Button>
  );
}

function visitFinding(detail: NoteDetail) {
  return detail.findings.find((finding) => finding.kind === "em");
}

export function approveLabel(detail: NoteDetail, code: string | null): string {
  if (detail.note.project) return code ? WORDS.confirmAudit(code) : WORDS.confirmAuditPlain;
  return code ? WORDS.approveCode(code) : WORDS.approve;
}

function confirmLabel(detail: NoteDetail, code: string | null): string {
  if (detail.note.project) return code ? WORDS.confirmAudit(code) : WORDS.confirmAuditPlain;
  return code ? WORDS.confirm(code) : WORDS.confirmPlain;
}

function ComplianceButtons({ detail, permissions, actions, onKeep, onAsk, questionCount }: Omit<ClaimActionsProps, "onFlag">) {
  const em = visitFinding(detail);
  const billed = em?.code_before ?? null;
  const supported = em?.code_after ?? null;
  return (
    <>
      <Button variant="plain" className={`text-secondary ${MAIN}`} onClick={onKeep} disabled={actions.pending}>
        {billed ? WORDS.keepBilled(billed) : WORDS.keepPlain}
      </Button>
      {permissions.ask ? <AskButton onAsk={onAsk} questionCount={questionCount} className={WIDE_ONLY} /> : null}
      <Button variant="primary" className={MAIN} onClick={() => void actions.decideCompliance("confirm", null)} pending={actions.pending}>
        {confirmLabel(detail, supported)} <WideHint shortcut="approve" onPrimary />
      </Button>
    </>
  );
}

function CoderButtons({ detail, permissions, actions, questionCount, onAsk }: Omit<ClaimActionsProps, "onFlag" | "onKeep">) {
  const code = claimedCode(visitFinding(detail));
  return (
    <>
      {permissions.ask ? <AskButton onAsk={onAsk} questionCount={questionCount} /> : null}
      {permissions.approve ? (
        <Button variant="primary" className={MAIN} data-target={APPROVE_TARGET} onClick={() => void actions.approve()} pending={actions.pending}>
          {approveLabel(detail, code)} <WideHint shortcut="approve" onPrimary />
        </Button>
      ) : null}
    </>
  );
}

export function moreItems({ permissions, questionCount, onAsk, onFlag }: Pick<ClaimActionsProps, "permissions" | "questionCount" | "onAsk" | "onFlag">): MenuItem[] {
  const items: MenuItem[] = [];
  if (permissions.compliance && permissions.ask) items.push({ key: "ask", label: askLabel(questionCount), onSelect: onAsk });
  if (permissions.flag) items.push({ key: "flag", label: WORDS.flag, onSelect: onFlag, tone: "danger" });
  return items;
}

function heldByCompliance({ detail, permissions }: Pick<ClaimActionsProps, "detail" | "permissions">): boolean {
  return detail.note.status === "ready" && detail.note.lane === "compliance" && !permissions.compliance;
}

export function ClaimMinorActions(props: ClaimActionsProps) {
  const { permissions, onFlag } = props;
  const more = moreItems(props);
  return (
    <>
      {heldByCompliance(props) ? <span className="text-subhead text-secondary">{WORDS.withCompliance}</span> : null}
      {more.length > 0 ? (
        <span className="sm:hidden short:inline!">
          <MenuButton label={WORDS.more} items={more} align="auto" />
        </span>
      ) : null}
      {permissions.flag ? (
        <Button variant="danger" className={WIDE_ONLY} onClick={onFlag}>
          {WORDS.flag}
        </Button>
      ) : null}
    </>
  );
}

export function ClaimMainActions(props: ClaimActionsProps) {
  const { permissions } = props;
  if (permissions.compliance) return <ComplianceButtons {...props} />;
  return permissions.approve || permissions.ask ? <CoderButtons {...props} /> : null;
}
