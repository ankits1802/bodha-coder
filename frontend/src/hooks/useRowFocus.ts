"use client";

import { useEffect, useRef, type MouseEvent, type RefObject } from "react";

const ROW_ACTION = "data-row-action";
const ROW_REMOVE = "data-row-remove";
const PAGE_MAIN = "main";

export interface RowFocus<T extends HTMLElement> {
  tableRef: RefObject<T | null>;
  onClickCapture: (event: MouseEvent<HTMLElement>) => void;
}

function focusLost(): boolean {
  const active = document.activeElement;
  return active === null || active === document.body || !active.isConnected;
}

function removeButton(table: HTMLElement, id: string): HTMLElement | null {
  return table.querySelector<HTMLElement>(`[data-entry="${CSS.escape(id)}"] [${ROW_REMOVE}]`);
}

export function useRowFocus<T extends HTMLElement = HTMLElement>(ids: string[]): RowFocus<T> {
  const tableRef = useRef<T>(null);
  const wanted = useRef<string[] | null>(null);

  useEffect(() => {
    const order = wanted.current;
    const root = tableRef.current;
    wanted.current = null;
    if (!order || !root || !focusLost()) return;
    const target = order.map((id) => removeButton(root, id)).find((button) => button !== null) ?? root;
    target.focus();
  });

  useEffect(
    () => () => {
      if (wanted.current && focusLost()) document.getElementById(PAGE_MAIN)?.focus();
    },
    [],
  );

  function onClickCapture(event: MouseEvent<HTMLElement>): void {
    if (!(event.target instanceof Element) || !event.target.closest(`[${ROW_ACTION}]`)) return;
    const id = event.target.closest<HTMLElement>("[data-entry]")?.dataset.entry;
    if (id === undefined) return;
    const index = ids.indexOf(id);
    wanted.current = [id, ids[index + 1], ids[index - 1]].filter((other): other is string => other !== undefined);
  }

  return { tableRef, onClickCapture };
}
