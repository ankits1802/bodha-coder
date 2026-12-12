import type { MeatElement, MeatElementState } from "../cdiView";
import { REVIEW_TEXT } from "../strings";
import { StateMark, type MarkState } from "./CheckList";
import { QuoteButton } from "./QuoteButton";

const WORDS = REVIEW_TEXT.cdi;

const MARKS: Record<MeatElementState, MarkState> = { met: "pass", no: "fail", not_found: "warn", unrated: "none" };

const TILES: Record<MeatElementState, string> = {
  met: "bg-highlight-ok text-ok-text",
  no: "bg-chip text-secondary",
  not_found: "bg-highlight-warn text-warn-text",
  unrated: "bg-transparent text-tertiary shadow-[inset_0_0_0_1px_var(--color-separator)]",
};

const TEXTS: Record<MeatElementState, string> = {
  met: "text-ok-text",
  no: "text-secondary",
  not_found: "text-warn-text",
  unrated: "text-tertiary",
};

export function MeatMarks({ elements }: { elements: MeatElement[] }) {
  const spoken = elements.map((element) => WORDS.elementMark(WORDS.elements[element.name], WORDS.elementStates[element.state])).join(", ");
  return (
    <span className="flex flex-wrap items-center gap-1.5">
      <span className="sr-only">{` ${spoken},`}</span>
      {elements.map((element) => (
        <span key={element.name} aria-hidden="true" className={`inline-flex h-7.5 items-center gap-0.5 rounded-control pr-1 pl-2 ${TILES[element.state]}`}>
          <span className="text-subhead font-bold">{WORDS.letters[element.name]}</span>
          <StateMark state={MARKS[element.state]} />
        </span>
      ))}
    </span>
  );
}

function ElementText({ element }: { element: MeatElement }) {
  if (element.state === "met" && element.quote) return <QuoteButton quote={element.quote} />;
  if (element.state === "not_found") {
    return (
      <>
        <span className="text-subhead text-warn-text">{WORDS.notFound}</span>
        {element.quote ? <span className="text-footnote text-secondary">{`“${element.quote}”`}</span> : null}
      </>
    );
  }
  return <span className="text-subhead text-secondary">{WORDS.elementWords[element.state]}</span>;
}

function ElementLine({ element }: { element: MeatElement }) {
  return (
    <li className="grid grid-cols-[1.125rem_5.5rem_minmax(0,1fr)] items-start gap-x-2">
      <StateMark state={MARKS[element.state]} />
      <span className={`min-h-6 pt-0.5 text-subhead font-semibold ${TEXTS[element.state]}`}>
        {WORDS.elements[element.name]}
        {element.state === "not_found" ? null : <span className="sr-only">{`, ${WORDS.elementStates[element.state]}`}</span>}
      </span>
      <span className="flex min-h-6 min-w-0 flex-wrap items-center gap-x-3 gap-y-0.5">
        <ElementText element={element} />
      </span>
    </li>
  );
}

export function MeatQuotes({ elements }: { elements: MeatElement[] }) {
  return (
    <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
      {elements.map((element) => (
        <ElementLine key={element.name} element={element} />
      ))}
    </ul>
  );
}
