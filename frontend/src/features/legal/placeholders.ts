const PLACEHOLDER = /\[[^\]]+\]/g;

export interface TextPart {
  text: string;
  placeholder: boolean;
}

export function splitPlaceholders(text: string): TextPart[] {
  const parts: TextPart[] = [];
  let next = 0;
  for (const match of text.matchAll(PLACEHOLDER)) {
    if (match.index > next) parts.push({ text: text.slice(next, match.index), placeholder: false });
    parts.push({ text: match[0], placeholder: true });
    next = match.index + match[0].length;
  }
  if (next < text.length) parts.push({ text: text.slice(next), placeholder: false });
  return parts;
}
