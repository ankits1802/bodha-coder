import { splitPlaceholders } from "../placeholders";
import type { LegalBlock, LegalDocumentData } from "../types";

export function placeholdersIn(text: string): string[] {
  return splitPlaceholders(text)
    .filter((part) => part.placeholder)
    .map((part) => part.text);
}

function blockTexts(block: LegalBlock): string[] {
  switch (block.kind) {
    case "bullets":
      return [...block.items];
    case "clauses":
      return block.items.flatMap((item) => [item.term, item.text]);
    case "table":
      return [block.table.caption, ...block.table.columns, ...block.table.rows.flat()];
    case "links":
      return [];
    default:
      return [block.text];
  }
}

export function documentTexts(document: LegalDocumentData): string[] {
  return [document.title, document.summary, ...document.sections.flatMap((section) => [section.heading, ...section.blocks.flatMap(blockTexts)])];
}
