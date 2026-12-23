import { UPLOAD_TEXT } from "../strings";
import { SPLIT_TEXT } from "./strings";

export function leaveQuestion(splitEdited: boolean, filesPrepared: boolean): string | null {
  if (splitEdited) return SPLIT_TEXT.view.leave;
  return filesPrepared ? UPLOAD_TEXT.leavePrepared : null;
}
