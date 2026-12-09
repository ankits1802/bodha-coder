import { SkeletonBlock, SkeletonFrame } from "@/components/ui/Skeleton";

const LINES = ["w-11/12", "w-10/12", "w-full", "w-9/12", "w-11/12", "w-8/12", "w-10/12", "w-7/12"];

export function NoteSkeleton({ label }: { label: string }) {
  return (
    <SkeletonFrame label={label}>
      <div className="flex w-full flex-col lg:h-full">
        <div className="flex flex-col gap-2.5 bg-surface px-4 pt-5 pb-4 sm:px-7">
          <SkeletonBlock className="h-7 w-64" />
          <SkeletonBlock className="h-4 w-96 max-w-full" />
        </div>
        <div className="flex flex-col border-t border-separator lg:flex-1 lg:flex-row">
          <div className="flex min-w-0 flex-col gap-3 bg-muted-panel px-6.5 py-6 lg:flex-[1_1_0]">
            {LINES.map((width, index) => (
              <SkeletonBlock key={index} className={`h-4 ${width}`} />
            ))}
          </div>
          <div className="flex min-w-0 flex-col gap-5 bg-surface px-7 py-6 lg:flex-[1.25_1_0]">
            <SkeletonBlock className="h-7 w-80 max-w-full" />
            <SkeletonBlock className="h-14 w-40" />
            <SkeletonBlock className="h-10 w-full" />
            <SkeletonBlock className="h-24 w-full" />
          </div>
        </div>
      </div>
    </SkeletonFrame>
  );
}
