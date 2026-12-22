"use client";

import type { HTMLAttributes, ReactNode, TdHTMLAttributes, ThHTMLAttributes } from "react";
import { hiddenEdges, isScrolling, pinnedShadow, useScrollEdges, type PinnedEdge } from "./useScrollEdges";

interface TableProps {
  label: string;
  minWidth?: "sm" | "md" | "lg" | "xl";
  pinned?: PinnedEdge;
  stacked?: boolean;
  children: ReactNode;
}

const MIN_WIDTHS = { sm: "min-w-105", md: "min-w-160", lg: "min-w-205", xl: "min-w-300" } as const;

const EDGE = "pointer-events-none absolute inset-y-0 z-2 w-8";

function pinnedClass(scrolling: boolean, pinned: PinnedEdge | undefined): string {
  return scrolling && pinned === undefined ? "pin-first" : "";
}

export function Table({ label, minWidth = "md", pinned, stacked = false, children }: TableProps) {
  const [scroller, edges] = useScrollEdges<HTMLDivElement>();
  const scrolling = isScrolling(edges) ? { role: "region", "aria-label": label, tabIndex: 0 } : {};
  const hidden = hiddenEdges(edges, pinned);
  return (
    <div className="@container/table relative isolate">
      <div ref={scroller} className={`relative overflow-x-auto ${pinnedClass(isScrolling(edges), pinned)} ${pinnedShadow(edges, pinned)}`} {...scrolling}>
        <table aria-label={label} className={`w-full border-collapse ${MIN_WIDTHS[minWidth]} ${stacked ? "stack-rows" : ""}`}>
          {children}
        </table>
      </div>
      {hidden.start ? <span aria-hidden="true" data-edge="start" className={`${EDGE} edge-fade-start left-0`} /> : null}
      {hidden.end ? <span aria-hidden="true" data-edge="end" className={`${EDGE} edge-fade-end right-0`} /> : null}
    </div>
  );
}

interface ThProps extends ThHTMLAttributes<HTMLTableCellElement> {
  wrap?: boolean;
}

export function Th({ className = "", wrap = false, ...rest }: ThProps) {
  return (
    <th
      scope="col"
      className={`border-b border-separator px-3 py-2.75 text-left first:pl-inset last:pr-inset text-caption font-medium text-secondary ${wrap ? "min-w-16" : "whitespace-nowrap"} ${className}`}
      {...rest}
    />
  );
}

export type CellPart = "title" | "select" | "field" | "menu" | "open";

interface TdProps extends TdHTMLAttributes<HTMLTableCellElement> {
  part?: CellPart;
  label?: string;
}

export function Td({ className = "", part, label, ...rest }: TdProps) {
  return <td data-cell={part} data-label={label} className={`border-b border-hairline px-3 py-3 align-middle first:pl-inset last:pr-inset ${className}`} {...rest} />;
}

interface RowProps extends HTMLAttributes<HTMLTableRowElement> {
  selected?: boolean;
}

export function Tr({ selected = false, className = "", ...rest }: RowProps) {
  const tone = selected ? "bg-row-selected" : "bg-surface hover:bg-row-hover";
  return <tr className={`${tone} last:[&>td]:border-b-0 ${className}`} {...rest} />;
}

export function GroupRow({ colSpan, children }: { colSpan: number; children: ReactNode }) {
  return (
    <tr>
      <th
        scope="colgroup"
        colSpan={colSpan}
        className="border-b border-hairline bg-group-row px-inset py-2 text-left text-caption font-semibold text-secondary"
      >
        {children}
      </th>
    </tr>
  );
}
