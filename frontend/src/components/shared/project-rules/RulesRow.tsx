import { Chevron } from "@/components/ui/Chevron";
import { RULE_TEXT } from "./strings";

interface RulesRowProps {
  approved: number;
  disabled?: boolean;
  needsProject?: boolean;
  onOpen: () => void;
}

export function RulesRow({
  approved,
  disabled = false,
  needsProject = false,
  onOpen,
}: RulesRowProps) {
  return (
    <div className="flex flex-col gap-1.5">
      <button
        type="button"
        disabled={disabled}
        onClick={onOpen}
        className="flex w-full items-center justify-between gap-3 rounded-field bg-page px-4 py-3 text-left hover:bg-row-hover disabled:cursor-not-allowed"
      >
        <span className="flex flex-wrap items-baseline gap-2">
          <span className="font-semibold">{RULE_TEXT.newProjectRow}</span>{" "}
          <span className="text-subhead text-secondary tabular-nums">
            {RULE_TEXT.approvedCount(approved)}
          </span>
        </span>
        <Chevron />
      </button>
      {needsProject ? (
        <span role="status" className="text-footnote text-bad-text">
          {RULE_TEXT.needsProject}
        </span>
      ) : null}
    </div>
  );
}
