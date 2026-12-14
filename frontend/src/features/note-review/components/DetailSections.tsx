import type { Finding } from "@/lib/api/types";
import { measureStatus } from "../findings";
import { SECTIONS } from "../reviewTabs";
import { REVIEW_TEXT } from "../strings";
import { DetailRow } from "./DetailRow";
import { MipsSection } from "./MipsSection";

const WORDS = REVIEW_TEXT.details;

export function MipsDetail({ findings }: { findings: Finding[] }) {
  const measures = findings.filter((item) => item.kind === "mips");
  if (measures.length === 0) return null;
  const met = measures.filter((item) => measureStatus(item) === "met").length;
  return (
    <DetailRow id={SECTIONS.mips} title={WORDS.mips} aside={WORDS.mipsMet(met, measures.length)} defaultOpen>
      <MipsSection measures={measures} />
    </DetailRow>
  );
}
