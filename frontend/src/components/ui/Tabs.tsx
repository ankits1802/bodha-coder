"use client";

import { useEffect, useId, useRef, type KeyboardEvent, type ReactNode } from "react";
import { fadeClass, useScrollEdges } from "./useScrollEdges";

export interface TabItem<V extends string> {
  value: V;
  label: string;
  short?: string;
  count?: number | null;
  attention?: string | null;
  attentionTone?: "warn" | "bad";
}

const ATTENTION_DOTS = { warn: "bg-warn", bad: "bg-bad" } as const;

export type TabActivation = "automatic" | "manual";

interface TabsProps<V extends string> {
  label: string;
  tabs: TabItem<V>[];
  value: V;
  onChange: (value: V) => void;
  activation?: TabActivation;
  headerClassName?: string;
  panelClassName?: string;
  panelData?: Record<`data-${string}`, string>;
  actions?: ReactNode;
  children: ReactNode;
}

const STEPS: Record<string, number> = { ArrowRight: 1, ArrowLeft: -1 };

function targetIndex(key: string, index: number, count: number): number | null {
  if (key === "Home") return 0;
  if (key === "End") return count - 1;
  const step = STEPS[key];
  return step === undefined ? null : (index + step + count) % count;
}

function revealTab(box: HTMLElement | null, tab: HTMLElement | null | undefined): void {
  if (!box || !tab) return;
  const shown = box.getBoundingClientRect();
  const place = tab.getBoundingClientRect();
  if (place.left < shown.left) box.scrollLeft -= shown.left - place.left;
  else if (place.right > shown.right) box.scrollLeft += place.right - shown.right;
}

function Name<V extends string>({ tab }: { tab: TabItem<V> }) {
  const rest = tab.short && tab.label.startsWith(tab.short) ? tab.label.slice(tab.short.length) : "";
  if (!rest) return <>{tab.label}</>;
  const gap = rest.startsWith(" ") ? " " : "";
  return (
    <>
      {tab.short}
      {gap}
      <span className="max-sm:hidden">{rest.slice(gap.length)}</span>
    </>
  );
}

function TabLabel<V extends string>({ tab }: { tab: TabItem<V> }) {
  const counted = tab.count !== undefined && tab.count !== null;
  return (
    <>
      <Name tab={tab} />
      {counted ? (
        <>
          {" "}
          <span className="ml-0.5 font-normal text-label-soft tabular-nums">{tab.count}</span>
        </>
      ) : null}
      {tab.attention ? (
        <>
          <span className="sr-only">, {tab.attention}</span>
          <span aria-hidden="true" className={`ml-1.5 inline-block size-1.5 rounded-full align-middle ${ATTENTION_DOTS[tab.attentionTone ?? "warn"]}`} />
        </>
      ) : null}
    </>
  );
}

export function Tabs<V extends string>(props: TabsProps<V>) {
  const { label, tabs, value, onChange, activation = "automatic", headerClassName = "", panelClassName = "", panelData, actions, children } = props;
  const prefix = useId();
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const [scroller, edges] = useScrollEdges<HTMLDivElement>();
  const chosen = tabs.findIndex((tab) => tab.value === value);

  useEffect(() => {
    revealTab(scroller.current, refs.current[chosen]);
  }, [chosen, scroller]);

  function onKeyDown(event: KeyboardEvent<HTMLButtonElement>, index: number): void {
    const next = targetIndex(event.key, index, tabs.length);
    const target = next === null ? undefined : tabs[next];
    if (next === null || !target) return;
    event.preventDefault();
    if (activation === "automatic") onChange(target.value);
    refs.current[next]?.focus();
  }

  return (
    <>
      <div className={headerClassName}>
        <div ref={scroller} className={`scroll-quiet -m-1 max-w-[calc(100%+0.5rem)] min-w-0 overflow-x-auto p-1 ${fadeClass(edges)}`}>
          <div role="tablist" aria-label={label} className="inline-flex rounded-input-group bg-control p-0.5">
            {tabs.map((tab, index) => {
              const on = tab.value === value;
              return (
                <button
                  key={tab.value}
                  ref={(node) => {
                    refs.current[index] = node;
                  }}
                  id={`${prefix}-tab-${tab.value}`}
                  type="button"
                  role="tab"
                  aria-selected={on}
                  aria-controls={`${prefix}-panel`}
                  tabIndex={on ? 0 : -1}
                  onClick={() => onChange(tab.value)}
                  onKeyDown={(event) => onKeyDown(event, index)}
                  className={`h-9 cursor-pointer rounded-field px-3.5 text-body font-semibold tracking-snug whitespace-nowrap pointer-coarse:min-h-11 transition-[background-color,box-shadow] duration-200 motion-reduce:transition-none ${on ? "bg-segment-on text-label shadow-segment-on" : "bg-transparent text-label-soft hover:bg-fill-hover"}`}
                >
                  <TabLabel tab={tab} />
                </button>
              );
            })}
          </div>
        </div>
        {actions}
      </div>
      <div id={`${prefix}-panel`} role="tabpanel" aria-labelledby={`${prefix}-tab-${value}`} tabIndex={0} className={panelClassName || undefined} {...panelData}>
        {children}
      </div>
    </>
  );
}
