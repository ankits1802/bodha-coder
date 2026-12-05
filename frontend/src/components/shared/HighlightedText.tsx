import { Fragment, type ReactNode } from "react";
import { highlightSegments, type Mark, type Segment } from "@/lib/highlight";
import { FOCUSED_HIGHLIGHT, HIGHLIGHT_OPENER, HIGHLIGHT_TONES, opensOnKey, type MarkHandler } from "./highlightMarks";

export interface MarkLabels {
  start: string;
  end: string;
}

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
  return (
    <span role="button" tabIndex={0} aria-haspopup="dialog" className={HIGHLIGHT_OPENER} onClick={(event) => open(event.currentTarget)} onKeyDown={opensOnKey(open)}>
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
            className={`text-label ${HIGHLIGHT_TONES[segment.tone]} ${segment.focused ? FOCUSED_HIGHLIGHT : ""}`}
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
