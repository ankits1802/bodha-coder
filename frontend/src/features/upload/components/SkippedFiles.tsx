import { InlineAlert } from "@/components/ui/InlineAlert";
import { UPLOAD_TEXT } from "../strings";
import { NAMES_LISTED } from "./UploadDone";

export function SkippedFiles({ names }: { names: string[] }) {
  const words = UPLOAD_TEXT.files;
  if (names.length === 0) return null;
  return <InlineAlert tone="warn">{names.length > NAMES_LISTED ? words.onlyNotesCount(names.length) : words.onlyNotes(names.join(", "))}</InlineAlert>;
}
