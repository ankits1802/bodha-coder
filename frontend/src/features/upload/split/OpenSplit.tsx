import { SplitView } from "./SplitView";
import type { FileSplit } from "./useFileSplit";

export function OpenSplit({ splitting }: { splitting: FileSplit }) {
  const { open } = splitting;
  if (open === null) return null;
  return <SplitView key={open} sourceId={open} changing={splitting.changing} onEdited={splitting.edit} onReady={splitting.ready} onClose={splitting.close} />;
}
