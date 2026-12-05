"use client";

import type { OrganizationChoice } from "@/lib/api/types";
import { organizationPath } from "@/lib/paths";
import { SHARED_TEXT } from "../strings";
import { NavEntry } from "./NavEntry";

interface OrganizationNavProps {
  organizations: readonly OrganizationChoice[];
  pathname: string;
  collapsed: boolean;
  onNavigate: () => void;
}

export function OrganizationNav({ organizations, pathname, collapsed, onNavigate }: OrganizationNavProps) {
  return (
    <div>
      <h2 className={collapsed ? "sr-only" : "m-0 px-2.5 pt-4.5 pb-1.5 font-sans text-micro font-semibold text-tertiary"}>
        {SHARED_TEXT.nav.organizationsGroup}
      </h2>
      <ul className="m-0 flex list-none flex-col gap-px p-0">
        {organizations.map((choice) => {
          const href = organizationPath(choice.id);
          return (
            <NavEntry
              key={choice.id}
              href={href}
              icon="building"
              label={choice.name}
              active={pathname === href || pathname.startsWith(`${href}/`)}
              collapsed={collapsed}
              onNavigate={onNavigate}
            />
          );
        })}
      </ul>
    </div>
  );
}
