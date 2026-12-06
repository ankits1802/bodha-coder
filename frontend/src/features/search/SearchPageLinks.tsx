import Link from "next/link";
import type { SearchPage } from "./searchPages";
import { SEARCH_TEXT } from "./strings";

export function SearchPageLinks({ pages, onOpen }: { pages: readonly SearchPage[]; onOpen: () => void }) {
  if (pages.length === 0) return null;
  return (
    <nav aria-label={SEARCH_TEXT.pages.label}>
      <ul className="m-0 flex list-none flex-col gap-0.5 p-0">
        {pages.map((page) => (
          <li key={page.key}>
            <Link
              href={page.path}
              onClick={onOpen}
              className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 rounded-field px-3 py-2.5 text-label no-underline hover:bg-row-hover"
            >
              <span className="text-body font-medium">{page.label}</span>
              <span className="text-subhead text-secondary">{page.place}</span>
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
