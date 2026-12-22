import type { RefObject } from "react";
import { buttonClasses } from "@/components/ui/buttonStyles";
import type { User } from "@/lib/api/types";
import { canSearch, canSearchPlatform } from "@/lib/roles";
import { openOverlay } from "../overlays";
import { SHARED_TEXT } from "../strings";
import { NavIcon } from "./NavIcon";

interface PhoneBarProps {
  user: User;
  menuId: string;
  open: boolean;
  buttonRef: RefObject<HTMLButtonElement | null>;
  onToggle: () => void;
}

export function PhoneBar({ user, menuId, open, buttonRef, onToggle }: PhoneBarProps) {
  return (
    <div className="sticky top-0 z-30 flex h-15 flex-none items-center gap-1 border-b border-separator bg-sidebar px-4 lg:hidden">
      <span className="mr-auto text-body-lg font-semibold">{SHARED_TEXT.brand}</span>
      {canSearch(user) || canSearchPlatform(user) ? (
        <button type="button" aria-label={SHARED_TEXT.nav.search} onClick={() => openOverlay("search")} className={buttonClasses("plain", "sm", "w-11")}>
          <NavIcon name="search" />
        </button>
      ) : null}
      <button ref={buttonRef} type="button" aria-expanded={open} aria-controls={menuId} onClick={onToggle} className={buttonClasses("plain", "sm")}>
        {open ? SHARED_TEXT.closeMenu : SHARED_TEXT.menu}
      </button>
    </div>
  );
}
