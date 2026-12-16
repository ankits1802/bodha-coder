import { InlineAlert } from "@/components/ui/InlineAlert";
import type { ClearinghouseConnection } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { CLEARINGHOUSE_TEXT } from "./strings";

interface ResponseCheckProps {
  connection: ClearinghouseConnection;
}

export function ResponseCheck({ connection }: ResponseCheckProps) {
  if (connection.transport !== "sftp" || !connection.polled_at) return null;
  const checked = `${CLEARINGHOUSE_TEXT.responsesChecked} ${formatDateTime(connection.polled_at)}`;
  return (
    <div className="sm:col-span-2">
      {connection.poll_error ? (
        <InlineAlert tone="warn">{`${checked}: ${connection.poll_error}`}</InlineAlert>
      ) : (
        <span role="status" className="text-footnote text-secondary">
          {checked}
        </span>
      )}
    </div>
  );
}
