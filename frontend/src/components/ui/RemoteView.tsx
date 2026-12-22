import type { ReactNode } from "react";
import { Button } from "./Button";
import { EmptyState } from "./EmptyState";
import { ErrorState } from "./ErrorState";
import { InlineAlert } from "./InlineAlert";
import { LoadingState } from "./LoadingState";
import { Panel } from "./Panel";

export type RemoteStatus<T> =
  | { status: "loading" }
  | { status: "error"; error: string }
  | { status: "success"; data: T; reloadError?: string };

export interface RemoteText {
  loading: string;
  empty: ReactNode;
  retry: string;
}

interface RemoteViewProps<T> {
  state: RemoteStatus<T>;
  text: RemoteText;
  isEmpty?: (data: T) => boolean;
  emptyAction?: ReactNode;
  skeleton?: ReactNode;
  panel?: boolean;
  onRetry: () => void;
  children: (data: T) => ReactNode;
}

function ReloadFailed({ message, retry, onRetry }: { message: string; retry: string; onRetry: () => void }) {
  const action = (
    <Button size="sm" onClick={onRetry}>
      {retry}
    </Button>
  );
  return (
    <InlineAlert tone="bad" action={action}>
      {message}
    </InlineAlert>
  );
}

export function RemoteView<T>({ state, text, isEmpty, emptyAction, skeleton, panel = false, onRetry, children }: RemoteViewProps<T>) {
  if (state.status === "loading") return skeleton ?? <LoadingState label={text.loading} />;
  if (state.status === "error") return <ErrorState message={state.error} retryLabel={text.retry} onRetry={onRetry} />;
  const failed = state.reloadError ? <ReloadFailed message={state.reloadError} retry={text.retry} onRetry={onRetry} /> : null;
  if (isEmpty?.(state.data)) {
    const empty = <EmptyState title={text.empty} action={emptyAction} />;
    return (
      <>
        {failed}
        {panel ? <Panel as="div">{empty}</Panel> : empty}
      </>
    );
  }
  return (
    <>
      {failed}
      {children(state.data)}
    </>
  );
}
