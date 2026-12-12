"use client";

import { useId, useState, type ReactNode } from "react";
import { Chevron } from "./Chevron";

export type DisclosureSize = "md" | "sm";
export type DisclosureMarker = "right" | "down";

interface DisclosureProps {
  title: ReactNode;
  aside?: ReactNode;
  actions?: ReactNode;
  open?: boolean;
  defaultOpen?: boolean;
  onOpenChange?: (open: boolean) => void;
  heading?: "h3" | "h4" | "h5";
  size?: DisclosureSize;
  marker?: DisclosureMarker;
  className?: string;
  children: ReactNode;
}

const EASE = "duration-300 ease-[cubic-bezier(0.2,0.8,0.2,1)] motion-reduce:transition-none";

const TURNED: Record<DisclosureMarker, string> = { right: "rotate-90", down: "rotate-180" };

const BUTTON: Record<DisclosureSize, string> = {
  md: "min-h-12 py-3 text-body-lg",
  sm: "min-h-9 py-2 text-callout",
};

const BODY: Record<DisclosureSize, string> = {
  md: "flex flex-col gap-3 px-1 pt-0.5 pb-5",
  sm: "flex flex-col gap-2 px-0.5 pb-3",
};

export function Disclosure(props: DisclosureProps) {
  const { title, aside, actions, heading: Heading = "h3", size = "md", marker = "right", className = "", children } = props;
  const [own, setOwn] = useState(props.defaultOpen ?? false);
  const open = props.open ?? own;
  const [shown, setShown] = useState(open);
  const panelId = useId();
  if (open && !shown) setShown(true);

  function toggle(): void {
    setOwn(!open);
    props.onOpenChange?.(!open);
  }

  return (
    <div className={`border-t border-hairline ${className}`}>
      <div className="flex items-center gap-2">
        <Heading className="m-0 min-w-0 flex-1 font-sans text-[length:inherit] font-normal">
          <button
            type="button"
            aria-expanded={open}
            aria-controls={panelId}
            onClick={toggle}
            className={`flex w-full cursor-pointer items-center gap-3 rounded-control border-0 bg-transparent px-1 text-left text-label transition-colors hover:bg-row-hover focus-visible:outline-offset-[-2px] ${BUTTON[size]}`}
          >
            <span className="min-w-0 flex-1">{title}</span>{" "}
            {aside ? <span className="min-w-0 max-w-[60%] truncate text-right text-subhead text-secondary">{aside}</span> : null}
            <Chevron direction={marker} className={`flex-none text-tertiary transition-transform ${EASE} ${open ? TURNED[marker] : ""}`} />
          </button>
        </Heading>
        {actions}
      </div>
      <div id={panelId} inert={!open} className={`grid transition-[grid-template-rows] ${EASE} ${open ? "grid-rows-[1fr]" : "grid-rows-[0fr]"}`}>
        <div className="min-h-0 overflow-hidden">{shown ? <div className={BODY[size]}>{children}</div> : null}</div>
      </div>
    </div>
  );
}
