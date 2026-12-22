import { SkeletonBlock, SkeletonFrame } from "@/components/ui/Skeleton";
import { QUEUE_TEXT } from "../strings";

const ROWS = ["w-40", "w-52", "w-36", "w-48", "w-44", "w-56"];

export function QueueSkeleton() {
  return (
    <SkeletonFrame label={QUEUE_TEXT.loading}>
      {ROWS.map((width) => (
        <div key={width} className="flex items-center gap-6 border-b border-hairline px-inset py-4 last:border-b-0">
          <SkeletonBlock className={`h-4 max-w-full ${width}`} />
          <SkeletonBlock className="h-4 w-28 max-sm:hidden" />
          <SkeletonBlock className="h-4 flex-1 max-md:hidden" />
          <SkeletonBlock className="ml-auto h-4 w-16" />
        </div>
      ))}
    </SkeletonFrame>
  );
}
