import type { ReactNode } from "react";
import type { CardPrice } from "./planPrice";

interface CardFrameProps {
  title: ReactNode;
  price: CardPrice;
  lines: string[];
  detailsId?: string;
  className?: string;
  children?: ReactNode;
}

export function CardFrame({ title, price, lines, detailsId, className = "", children }: CardFrameProps) {
  return (
    <article className={`relative flex min-w-0 flex-col gap-4 rounded-panel bg-surface p-5 shadow-panel ${className}`}>
      <h3 className="m-0 text-headline font-semibold tracking-headline">{title}</h3>
      <div id={detailsId} className="flex flex-col gap-4">
        <p className="m-0 flex flex-wrap items-baseline gap-x-1.5">
          <span className="text-stat font-bold tracking-title tabular-nums">{price.amount}</span>
          <span className="text-footnote text-secondary">{price.unit}</span>
        </p>
        <ul className="m-0 flex list-none flex-col gap-1.5 p-0 text-body text-label-soft">
          {lines.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      </div>
      {children ? <div className="mt-auto flex flex-col gap-2 pt-1">{children}</div> : null}
    </article>
  );
}
