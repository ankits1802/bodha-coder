import { Fragment, type KeyboardEvent, type ReactNode } from "react";
import { highlightSegments, type HighlightTone, type Mark, type Segment } from "@/lib/highlight";

const TONES: Record<HighlightTone, string> = {
  ok: "hl-ok",
  warn: "hl-warn",
  bad: "hl-bad",
};

const FOCUSED = "hl-focus";
const OPENER = "cursor-pointer rounded-[3px] focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-focus";

export interface MarkLabels {
  start: string;
  end: string;
}

export type MarkHandler = (keys: string[], element: HTMLElement) => void;

interface HighlightedTextProps {
  text: string;
  marks: Mark[];
  labels?: MarkLabels;
  className?: string;
  onMark?: MarkHandler;
}

function MarkContent({ segment, labels, onMark }: { segment: Segment; labels?: MarkLabels; onMark?: MarkHandler }) {
  const content: ReactNode = (
    <>
      {labels ? <span className="sr-only">{`${labels.start} `}</span> : null}
      {segment.text}
      {labels ? <span className="sr-only">{` ${labels.end}`}</span> : null}
    </>
  );
  const keys = segment.keys ?? [];
  if (!onMark || keys.length === 0) return content;
  const open = (element: HTMLElement) => onMark(keys, element);
  const onKey = (event: KeyboardEvent<HTMLSpanElement>) => {
    if (event.key !== "Enter" && event.key !== " ") return;
    event.preventDefault();
    open(event.currentTarget);
  };
  return (
    <span role="button" tabIndex={0} aria-haspopup="dialog" className={OPENER} onClick={(event) => open(event.currentTarget)} onKeyDown={onKey}>
      {content}
    </span>
  );
}

export function HighlightedText({ text, marks, labels, className = "", onMark }: HighlightedTextProps) {
  const segments = highlightSegments(text, marks);
  return (
    <p className={`m-0 whitespace-pre-wrap break-words ${className}`}>
      {segments.map((segment, index) =>
        segment.tone ? (
          <mark
            key={index}
            data-focused={segment.focused ? "" : undefined}
            className={`text-label ${TONES[segment.tone]} ${segment.focused ? FOCUSED : ""}`}
          >
            <MarkContent segment={segment} labels={labels} onMark={onMark} />
          </mark>
        ) : (
          <Fragment key={index}>{segment.text}</Fragment>
        ),
      )}
    </p>
  );
}
