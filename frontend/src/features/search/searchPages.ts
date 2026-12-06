import { APPEARANCE_PATH } from "@/lib/paths";
import { SEARCH_TEXT } from "./strings";

export interface SearchPage {
  key: string;
  label: string;
  place: string;
  path: string;
  words: readonly string[];
}

export const MIN_PAGE_MATCH = 3;

export const SEARCH_PAGES: readonly SearchPage[] = [
  {
    key: "appearance",
    label: SEARCH_TEXT.pages.appearance,
    place: SEARCH_TEXT.pages.account,
    path: APPEARANCE_PATH,
    words: ["appearance", "theme", "dark", "light", "text size", "font size", "reduce motion"],
  },
];

export function matchingPages(text: string): SearchPage[] {
  const typed = text.trim().toLocaleLowerCase();
  if (typed.length < MIN_PAGE_MATCH) return [];
  return SEARCH_PAGES.filter((page) => page.words.some((word) => word.startsWith(typed) || typed.includes(word)));
}
