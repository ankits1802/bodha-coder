"use client";

import { useEffect, useRef, type RefObject } from "react";
import { Button } from "@/components/ui/Button";
import { floatingStyle, type FloatingStyle } from "@/components/ui/floating";
import { StatusDot } from "@/components/ui/StatusDot";
import type { Finding } from "@/lib/api/types";
import { findingStatus } from "../findings";
import { REVIEW_TEXT } from "../strings";

export interface Peek {
  keys: string[];
  anchor: HTMLElement;
  opener: HTMLElement;
  style: FloatingStyle;
}

const ROOM = 240;
const WIDTH = 360;

export function peekAt(keys: string[], anchor: HTMLElement, opener: HTMLElement = anchor): Peek {
  const viewport = { width: window.innerWidth, height: window.innerHeight };
  const style = floatingStyle(anchor.getBoundingClientRect(), viewport, ROOM, "auto", WIDTH);
  return { keys, anchor, opener, style: { ...style, maxWidth: Math.min(style.maxWidth, WIDTH) } };
}

interface FindingPeekProps {
  peek: Peek | null;
  findings: Finding[];
  onShow: (key: string) => void;
  onClose: () => void;
}

function useDismiss(peek: Peek | null, card: RefObject<HTMLDivElement | null>, onClose: () => void): void {
  useEffect(() => {
    if (!peek) return;
    card.current?.focus({ preventScroll: true });
    const inside = (target: EventTarget | null) =>
      target instanceof Node && (card.current?.contains(target) || peek.anchor.contains(target) || peek.opener.contains(target));
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      onClose();
      peek.opener.focus();
    };
    const onPointer = (event: MouseEvent) => {
      if (!inside(event.target)) onClose();
    };
    const onScroll = (event: Event) => {
      if (!inside(event.target)) onClose();
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onPointer);
    window.addEventListener("scroll", onScroll, true);
    window.addEventListener("resize", onClose);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onPointer);
      window.removeEventListener("scroll", onScroll, true);
      window.removeEventListener("resize", onClose);
    };
  }, [peek, card, onClose]);
}

export function FindingPeek({ peek, findings, onShow, onClose }: FindingPeekProps) {
  const card = useRef<HTMLDivElement>(null);
  useDismiss(peek, card, onClose);
  if (!peek) return null;
  const shown = findings.filter((finding) => peek.keys.includes(finding.key));
  return (
    <div
      ref={card}
      role="dialog"
      aria-label={REVIEW_TEXT.peek.label}
      tabIndex={-1}
      style={peek.style}
      className="fixed z-40 flex w-90 flex-col gap-3.5 overflow-y-auto rounded-field bg-surface p-4 shadow-dialog outline-none"
    >
      {shown.map((finding) => {
        const status = findingStatus(finding);
        return (
          <section key={finding.key} aria-label={finding.title} className="flex flex-col gap-1.5">
            <span className="flex flex-wrap items-center gap-2">
              <span className="font-medium">{finding.title}</span>
              <StatusDot tone={status.tone}>{status.label}</StatusDot>
            </span>
            {finding.reasoning ? <p className="m-0 line-clamp-3 text-footnote text-secondary">{finding.reasoning}</p> : null}
            <Button size="sm" className="self-start" onClick={() => onShow(finding.key)}>
              {REVIEW_TEXT.peek.show}
            </Button>
          </section>
        );
      })}
    </div>
  );
}
