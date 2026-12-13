"use client";

import type { HTMLAttributes, ReactNode, TdHTMLAttributes, ThHTMLAttributes } from "react";
import { fadeClass, isScrolling, useScrollEdges, type PinnedEdge } from "./useScrollEdges";

interface TableProps {
  label: string;
  minWidth?: "sm" | "md" | "lg" | "xl";
  pinned?: PinnedEdge;
  children: ReactNode;
}

const MIN_WIDTHS = { sm: "min-w-105", md: "min-w-160", lg: "min-w-205", xl: "min-w-300" } as const;

export function Table({ label, minWidth = "md", pinned, children }: TableProps) {
  const [scroller, edges] = useScrollEdges<HTMLDivElement>();
  const scrolling = isScrolling(edges) ? { role: "region", "aria-label": label, tabIndex: 0 } : {};
  return (
    <div ref={scroller} className={`relative overflow-x-auto ${fadeClass(edges, pinned)}`} {...scrolling}>
      <table aria-label={label} className={`w-full border-collapse ${MIN_WIDTHS[minWidth]}`}>
        {children}
      </table>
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
      className={`border-b border-separator px-3 py-2.75 text-left first:pl-4 last:pr-4 text-caption font-medium text-secondary ${wrap ? "min-w-16" : "whitespace-nowrap"} ${className}`}
      {...rest}
    />
  );
}

export function Td({ className = "", ...rest }: TdHTMLAttributes<HTMLTableCellElement>) {
  return <td className={`border-b border-hairline px-3 py-3 align-middle first:pl-4 last:pr-4 ${className}`} {...rest} />;
}

interface RowProps extends HTMLAttributes<HTMLTableRowElement> {
  selected?: boolean;
}

export function Tr({ selected = false, className = "", ...rest }: RowProps) {
  const tone = selected ? "bg-row-selected" : "hover:bg-row-hover";
  return <tr className={`${tone} last:[&>td]:border-b-0 ${className}`} {...rest} />;
}

export function GroupRow({ colSpan, children }: { colSpan: number; children: ReactNode }) {
  return (
    <tr>
      <th
        scope="colgroup"
        colSpan={colSpan}
        className="border-b border-hairline bg-group-row px-4 py-2 text-left text-caption font-semibold text-secondary"
      >
        {children}
      </th>
    </tr>
  );
}
