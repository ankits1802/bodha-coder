import type { CSSProperties } from "react";
import { ToneDot } from "@/components/ui/StatusDot";
import type { NoteDetail } from "@/lib/api/types";
import { SCORE_MAX, passing, type CheckLine } from "../auditView";
import { auditRiskCount, highestAuditRisk, severityTone } from "../findings";
import { REVIEW_TEXT } from "../strings";
import styles from "./review.module.css";

const WORDS = REVIEW_TEXT.readiness;
const SIZE = 104;
const RADIUS = 44;
const STROKE = 8;
const LENGTH = 2 * Math.PI * RADIUS;

function ScoreRing({ score }: { score: number }) {
  const center = SIZE / 2;
  const drawn = (score / SCORE_MAX) * LENGTH;
  const arc = { strokeDasharray: LENGTH, strokeDashoffset: LENGTH - drawn, "--ring-length": LENGTH } as CSSProperties;
  return (
    <svg width={SIZE} height={SIZE} viewBox={`0 0 ${SIZE} ${SIZE}`} role="img" aria-label={WORDS.ring(score, SCORE_MAX)} className="flex-none">
      <circle cx={center} cy={center} r={RADIUS} fill="none" stroke="currentColor" strokeWidth={STROKE} className="text-fill" />
      <circle
        cx={center}
        cy={center}
        r={RADIUS}
        fill="none"
        stroke="currentColor"
        strokeWidth={STROKE}
        strokeLinecap="round"
        transform={`rotate(-90 ${center} ${center})`}
        className={`text-label ${styles.ring}`}
        style={arc}
      />
      <text x={center} y={center} dominantBaseline="central" textAnchor="middle" className="fill-current text-stat font-semibold tabular-nums">
        {score}
      </text>
    </svg>
  );
}

function RiskWord({ detail }: { detail: Pick<NoteDetail, "analysis" | "findings"> }) {
  if (detail.analysis?.status !== "succeeded") return null;
  const highest = highestAuditRisk(detail.findings);
  return (
    <p className="m-0 flex items-center gap-2.5 text-title3 font-semibold tracking-headline">
      <ToneDot tone={highest ? severityTone(highest) : "ok"} />
      {highest ? WORDS.risk(highest, auditRiskCount(detail.findings)) : WORDS.noRisk}
    </p>
  );
}

interface ReadinessHeroProps {
  detail: Pick<NoteDetail, "analysis" | "findings">;
  score: number | null;
  findings: number;
  required: CheckLine[];
}

export function ReadinessHero({ detail, score, findings, required }: ReadinessHeroProps) {
  const facts = [WORDS.findings(findings), required.length > 0 ? WORDS.required(passing(required), required.length) : null].filter(Boolean);
  const summary = detail.analysis?.audit.auditSummary;
  return (
    <section aria-label={REVIEW_TEXT.tabs.audit} className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
        {score !== null ? <ScoreRing score={score} /> : null}
        <div className="flex min-w-0 flex-col gap-1">
          <RiskWord detail={detail} />
          <p className="m-0 text-body-lg text-secondary">{facts.join(" · ")}</p>
        </div>
      </div>
      {summary ? <p className="m-0 text-body leading-relaxed text-label-soft">{summary}</p> : null}
    </section>
  );
}
