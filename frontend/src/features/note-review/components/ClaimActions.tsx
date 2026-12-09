"use client";

import { KeyHint } from "@/components/shared/shortcuts/KeyHint";
import type { ShortcutId } from "@/components/shared/shortcuts/registry";
import { Button } from "@/components/ui/Button";
import { MenuButton, type MenuItem } from "@/components/ui/MenuButton";
import type { NoteDetail } from "@/lib/api/types";
import type { ReviewPermissions } from "../permissions";
import { REVIEW_TEXT } from "../strings";
import { APPROVE_TARGET } from "../useFindingFocus";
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
const WIDE_ONLY = "max-sm:hidden";
const SNUG = "max-sm:px-3";

function WideHint({ shortcut, onPrimary }: { shortcut: ShortcutId; onPrimary: boolean }) {
  return (
    <span className={WIDE_ONLY}>
      <KeyHint shortcut={shortcut} onPrimary={onPrimary} />
    </span>
  );
}

function askLabel(questionCount: number): string {
  return questionCount > 0 ? WORDS.askCount(questionCount) : WORDS.askForAddendum;
}

function AskButton({ onAsk, questionCount, primary, className = "" }: Pick<ClaimActionsProps, "onAsk" | "questionCount"> & { primary: boolean; className?: string }) {
  return (
    <Button variant={primary ? "primary" : "secondary"} className={`${SNUG} ${className}`} onClick={onAsk}>
      {askLabel(questionCount)} <WideHint shortcut="askProvider" onPrimary={primary} />
    </Button>
  );
}

function ApproveLabel({ asking }: { asking: boolean }) {
  if (!asking) return <>{WORDS.approve}</>;
  return (
    <>
      <span aria-hidden="true" className="sm:hidden">
        {WORDS.approve}
      </span>
      <span className="max-sm:sr-only">{WORDS.approveWithoutAsking}</span>
    </>
  );
}

function ComplianceButtons({ detail, permissions, actions, onKeep, onAsk, questionCount }: Omit<ClaimActionsProps, "onFlag">) {
  const em = detail.findings.find((finding) => finding.kind === "em");
  const billed = em?.code_before ?? null;
  const supported = em?.code_after ?? null;
  return (
    <>
      <Button variant="plain" className={`text-secondary ${SNUG}`} onClick={onKeep} disabled={actions.pending}>
        {billed ? WORDS.keepBilled(billed) : WORDS.keepPlain}
      </Button>
      {permissions.ask ? <AskButton onAsk={onAsk} questionCount={questionCount} primary={false} className={WIDE_ONLY} /> : null}
      <Button variant="primary" className={SNUG} onClick={() => void actions.decideCompliance("confirm", null)} pending={actions.pending}>
        {supported ? WORDS.confirm(supported) : WORDS.confirmPlain}
      </Button>
    </>
  );
}

function CoderButtons({ permissions, actions, questionCount, onAsk }: Omit<ClaimActionsProps, "onFlag" | "onKeep">) {
  const asking = permissions.ask && questionCount > 0;
  return (
    <>
      {permissions.approve ? (
        <Button
          variant={asking ? "secondary" : "primary"}
          className={SNUG}
          data-target={APPROVE_TARGET}
          onClick={() => void actions.approve()}
          pending={actions.pending}
        >
          <ApproveLabel asking={asking} /> <WideHint shortcut="approve" onPrimary={!asking} />
        </Button>
      ) : null}
      {permissions.ask ? <AskButton onAsk={onAsk} questionCount={questionCount} primary={asking} /> : null}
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

export function ClaimActions(props: ClaimActionsProps) {
  const { permissions, onFlag } = props;
  const more = moreItems(props);
  return (
    <>
      {heldByCompliance(props) ? <span className="text-subhead text-secondary">{WORDS.withCompliance}</span> : null}
      {more.length > 0 ? (
        <span className="sm:hidden">
          <MenuButton label={WORDS.more} items={more} align="auto" />
        </span>
      ) : null}
      {permissions.flag ? (
        <Button variant="danger" className={WIDE_ONLY} onClick={onFlag}>
          {WORDS.flag}
        </Button>
      ) : null}
      {permissions.compliance ? <ComplianceButtons {...props} /> : null}
      {!permissions.compliance && (permissions.approve || permissions.ask) ? <CoderButtons {...props} /> : null}
    </>
  );
}
