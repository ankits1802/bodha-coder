"use client";

import { useId, useState } from "react";
import { Button } from "@/components/ui/Button";
import { StatusDot, type StatusTone } from "@/components/ui/StatusDot";
import { ExportAddendumLink } from "@/components/shared/query-governance/ExportAddendumLink";
import type { AddendumRequestView, RequestStatus } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { CHANNEL_LABELS } from "@/lib/labels";
import { OTHER_ANSWER } from "@/lib/questionAnswers";
import { remindWaits, requestActivity } from "../requestActivity";
import { REVIEW_TEXT } from "../strings";
import { SectionLabel } from "./SectionLabel";

const TONES: Record<RequestStatus, StatusTone> = { sent: "warn", answered: "ok", expired: "bad", cancelled: "neutral" };

export interface RequestControls {
  canManage: (request: AddendumRequestView) => boolean;
  canAskAgain: boolean;
  remind: (requestId: string, extend: boolean) => void;
  remindPending: boolean;
  remindMessage: string | null;
  cancel: (requestId: string) => void;
  cancelPending: boolean;
  askAgain: (requestId: string) => void;
  askAgainPending: boolean;
}

interface RequestListProps {
  noteId: string;
  requests: AddendumRequestView[];
  controls: RequestControls;
}

function answerFor(request: AddendumRequestView, key: string): string | null {
  const answer = request.answers?.find((item) => item.key === key);
  if (!answer) return null;
  return [answer.choice === OTHER_ANSWER ? null : answer.choice, answer.comment].filter(Boolean).join(" · ");
}

function SentActions({ request, controls }: { request: AddendumRequestView; controls: RequestControls }) {
  const words = REVIEW_TEXT.questions;
  const [now] = useState(() => new Date());
  const waiting = remindWaits(request, now);
  return (
    <span className="flex flex-wrap items-center gap-3">
      <Button size="sm" onClick={() => controls.remind(request.id, false)} pending={controls.remindPending} disabled={waiting}>
        {waiting && request.remind_after ? words.remindAfter(formatDateTime(request.remind_after)) : words.remind}
      </Button>
      {request.extended || waiting ? null : (
        <Button size="sm" variant="plain" onClick={() => controls.remind(request.id, true)} pending={controls.remindPending}>
          {words.remindAndExtend}
        </Button>
      )}
      <Button size="sm" variant="plain" onClick={() => controls.cancel(request.id)} pending={controls.cancelPending}>
        {words.cancelRequest}
      </Button>
      {controls.remindMessage ? <span role="status" className="text-footnote text-secondary">{controls.remindMessage}</span> : null}
    </span>
  );
}

function RequestItem({ noteId, request, controls }: { noteId: string; request: AddendumRequestView; controls: RequestControls }) {
  const words = REVIEW_TEXT.questions;
  const activity = requestActivity(request);
  return (
    <li className="flex flex-col gap-2 border-t border-hairline px-1 py-4 first:border-t-0">
      <span className="flex flex-wrap items-center justify-between gap-2">
        <StatusDot tone={TONES[request.status]}>{words.requestStatus[request.status]}</StatusDot>
        <span className="text-footnote text-secondary">
          {[CHANNEL_LABELS[request.channel], words.sentOn(formatDateTime(request.sent_at)), request.hold_claim ? words.held : null]
            .filter(Boolean)
            .join(" · ")}
        </span>
      </span>
      {activity.length > 0 ? <span className="text-footnote text-secondary">{activity.join(" · ")}</span> : null}
      <ol className="m-0 flex flex-col gap-1 pl-4.5">
        {request.questions.map((question) => (
          <li key={question.key}>
            <span className="font-medium">{question.text}</span>
            {answerFor(request, question.key) ? <span className="block text-secondary">{answerFor(request, question.key)}</span> : null}
          </li>
        ))}
      </ol>
      {request.addendum_text ? <p className="m-0 rounded-field bg-chip px-3.5 py-2.5 whitespace-pre-wrap">{request.addendum_text}</p> : null}
      {request.status === "sent" && controls.canManage(request) ? <SentActions request={request} controls={controls} /> : null}
      {request.status === "expired" && controls.canAskAgain ? (
        <Button size="sm" className="self-start" onClick={() => controls.askAgain(request.id)} pending={controls.askAgainPending}>
          {words.askAgain}
        </Button>
      ) : null}
      {request.status === "answered" ? <ExportAddendumLink noteId={noteId} requestId={request.id} /> : null}
    </li>
  );
}

export function RequestList({ noteId, requests, controls }: RequestListProps) {
  const headingId = useId();
  if (requests.length === 0) return null;
  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-1">
      <SectionLabel id={headingId}>{REVIEW_TEXT.questions.requests}</SectionLabel>
      <ul className="m-0 list-none border-b border-hairline p-0">
        {requests.map((request) => (
          <RequestItem key={request.id} noteId={noteId} request={request} controls={controls} />
        ))}
      </ul>
    </section>
  );
}
