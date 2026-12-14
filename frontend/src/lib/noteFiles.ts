export const PDF_TYPE = "application/pdf";
export const DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
export const NOTE_TYPES = [PDF_TYPE, DOCX_TYPE] as const;
export const PDF_SUFFIX = ".pdf";
export const DOCX_SUFFIX = ".docx";
const NOTE_SUFFIXES = [PDF_SUFFIX, DOCX_SUFFIX] as const;

export const NOTE_FILE_ACCEPT = [...NOTE_TYPES, ...NOTE_SUFFIXES].join(",");

export function isNoteType(name: string, type: string): boolean {
  const lowered = name.toLowerCase();
  return (NOTE_TYPES as readonly string[]).includes(type) || NOTE_SUFFIXES.some((suffix) => lowered.endsWith(suffix));
}

export function isNoteFile(file: File): boolean {
  return isNoteType(file.name, file.type);
}
