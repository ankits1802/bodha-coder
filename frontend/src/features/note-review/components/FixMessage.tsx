import type { NoteDetail } from "@/lib/api/types";
import { formatCalendarDay } from "@/lib/format";
import { providerMessage } from "../fixMessage";
import { REVIEW_TEXT } from "../strings";

const WORDS = REVIEW_TEXT.fix;

export function FixMessage({ detail }: { detail: NoteDetail }) {
  const { lines, waiting } = providerMessage(detail);
  if (lines.length === 0) return <p className="m-0 text-body text-secondary">{WORDS.nothingToAsk}</p>;
  return (
    <div className="flex flex-col gap-3.5 rounded-panel bg-surface p-5 shadow-panel">
      <div>
        <p className="m-0 text-body-lg font-semibold">{detail.note.provider.name}</p>
        <p className="m-0 text-body text-secondary">{WORDS.visitOf(formatCalendarDay(detail.note.service_date, "year"))}</p>
      </div>
      <ol className="m-0 flex flex-col gap-3 pl-5 text-body-lg">
        {lines.map((line) => (
          <li key={line.key} className="wrap-anywhere">
            {line.text}
            {line.detail ? <span className="block text-body text-secondary">{line.detail}</span> : null}
          </li>
        ))}
      </ol>
      {waiting > 0 ? <p className="m-0 text-subhead text-secondary">{REVIEW_TEXT.askDialog.heldBack(waiting)}</p> : null}
    </div>
  );
}
