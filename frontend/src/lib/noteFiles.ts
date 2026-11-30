const NOTE_TYPES = ["application/pdf", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"] as const;
const NOTE_SUFFIXES = [".pdf", ".docx"] as const;

export const NOTE_FILE_ACCEPT = [...NOTE_TYPES, ...NOTE_SUFFIXES].join(",");

export function isNoteFile(file: File): boolean {
  const name = file.name.toLowerCase();
  return (NOTE_TYPES as readonly string[]).includes(file.type) || NOTE_SUFFIXES.some((suffix) => name.endsWith(suffix));
}
