const UNREADABLE = "\ufffd";
const WINDOWS_ENCODING = "windows-1252";

export async function readTextFile(file: Blob): Promise<string> {
  const bytes = await file.arrayBuffer();
  const text = new TextDecoder().decode(bytes);
  return text.includes(UNREADABLE) ? new TextDecoder(WINDOWS_ENCODING).decode(bytes) : text;
}
