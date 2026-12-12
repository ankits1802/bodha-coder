import type { Metadata } from "next";
import { Suspense } from "react";
import { VisitLevelsScreen } from "@/features/insights/VisitLevelsScreen";
import { VISIT_LEVELS_TEXT } from "@/features/insights/visitLevelText";

export const metadata: Metadata = { title: VISIT_LEVELS_TEXT.title };

export default function VisitLevelsPage() {
  return (
    <Suspense>
      <VisitLevelsScreen />
    </Suspense>
  );
}
