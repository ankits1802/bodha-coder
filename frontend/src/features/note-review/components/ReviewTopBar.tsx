"use client";

import Link from "next/link";
import { shortcutTitle } from "@/components/shared/shortcuts/registry";
import { useIsMac } from "@/components/shared/shortcuts/useIsMac";
import { Button } from "@/components/ui/Button";
import { buttonClasses } from "@/components/ui/buttonStyles";
import { Chevron } from "@/components/ui/Chevron";
import { MenuButton, type MenuItem } from "@/components/ui/MenuButton";
import { REVIEW_TEXT } from "../strings";
import type { Neighbours, Step } from "../useNoteData";
import { ReplacePdfPicker, type ReplacePdf } from "./ReplacePdfButton";

interface ReviewTopBarProps {
  backHref: string;
  title: string | null;
  patient?: string | null;
  neighbours: Neighbours;
  onGo: (step: Step) => void;
  onOpenPdf: (() => void) | null;
  pdfPending: boolean;
  replacePdf?: ReplacePdf | null;
}

function StepButton({ target, label, direction, onGo }: { target: Step | null; label: string; direction: "left" | "right"; onGo: (step: Step) => void }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      disabled={target === null}
      onClick={() => target && onGo(target)}
      className="flex h-8 w-8 pointer-coarse:size-11 cursor-pointer items-center justify-center rounded-nav text-label hover:bg-surface disabled:cursor-not-allowed disabled:text-quaternary disabled:hover:bg-transparent"
    >
      <Chevron direction={direction} className="flex-none" />
    </button>
  );
}

interface FileActionsProps extends Pick<ReviewTopBarProps, "onOpenPdf" | "pdfPending"> {
  onReplace: (() => void) | null;
}

function FileActions({ onOpenPdf, pdfPending, onReplace }: FileActionsProps) {
  const items: MenuItem[] = [];
  if (onOpenPdf) items.push({ key: "open", label: REVIEW_TEXT.originalPdf, onSelect: onOpenPdf, disabled: pdfPending });
  if (onReplace) items.push({ key: "replace", label: REVIEW_TEXT.replacePdf.open, onSelect: onReplace });
  if (items.length === 0) return null;
  return (
    <>
      <span className="flex items-center gap-2 max-md:hidden">
        {onOpenPdf ? (
          <Button onClick={onOpenPdf} pending={pdfPending}>
            {REVIEW_TEXT.originalPdf}
          </Button>
        ) : null}
        {onReplace ? <Button onClick={onReplace}>{REVIEW_TEXT.replacePdf.open}</Button> : null}
      </span>
      <span className="md:hidden">
        <MenuButton label={REVIEW_TEXT.moreActions} items={items} />
      </span>
    </>
  );
}

function BarTitle({ title, patient, neighbours }: Pick<ReviewTopBarProps, "title" | "patient" | "neighbours">) {
  const place = neighbours.index === null ? null : REVIEW_TEXT.position(neighbours.index, neighbours.total);
  return (
    <div className="flex min-w-0 flex-1 flex-col items-center leading-tight">
      {title ? <span className={`max-w-full truncate text-callout font-semibold ${patient ? "max-lg:hidden" : ""}`}>{title}</span> : null}
      {patient ? <span className="max-w-full truncate text-callout font-semibold lg:hidden">{patient}</span> : null}
      {place ? <span className="text-caption text-secondary">{place}</span> : null}
    </div>
  );
}

export function ReviewTopBar(props: ReviewTopBarProps) {
  const { backHref, title, patient = null, neighbours, onGo, onOpenPdf, pdfPending, replacePdf = null } = props;
  const mac = useIsMac();
  const files = { onOpenPdf, pdfPending };
  return (
    <div
      data-usage-step="navigation"
      className="sticky top-0 z-10 flex h-14 flex-none items-center justify-between gap-2 border-b border-separator bg-surface/95 px-2 backdrop-blur-xl sm:gap-3 sm:px-4 short:static short:h-12"
    >
      <Link href={backHref} aria-label={REVIEW_TEXT.backToQueue} className={buttonClasses("plain", "md", "px-3")}>
        <Chevron direction="left" className="flex-none" />
        <span className="max-md:hidden">{REVIEW_TEXT.backToQueue}</span>
      </Link>
      <BarTitle title={title} patient={patient} neighbours={neighbours} />
      <div className="flex flex-none items-center gap-1 sm:gap-2">
        <div className="flex rounded-segment bg-control p-0.5">
          <StepButton target={neighbours.previous} label={shortcutTitle("previousNote", mac)} direction="left" onGo={onGo} />
          <StepButton target={neighbours.next} label={shortcutTitle("nextNote", mac)} direction="right" onGo={onGo} />
        </div>
        {replacePdf ? (
          <ReplacePdfPicker {...replacePdf}>{(choose) => <FileActions {...files} onReplace={choose} />}</ReplacePdfPicker>
        ) : (
          <FileActions {...files} onReplace={null} />
        )}
      </div>
    </div>
  );
}
