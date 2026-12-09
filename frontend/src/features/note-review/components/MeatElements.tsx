import type { MeatElement, MeatElementState } from "../cdiView";
import { REVIEW_TEXT } from "../strings";
import { StateMark, type MarkState } from "./CheckList";
import { QuoteButton } from "./QuoteButton";

const WORDS = REVIEW_TEXT.cdi;

const MARKS: Record<MeatElementState, MarkState> = { met: "pass", no: "fail", not_found: "warn", unrated: "none" };

export function MeatMarks({ elements }: { elements: MeatElement[] }) {
  return (
    <span className="flex flex-wrap items-center gap-x-3.5">
      {elements.map((element) => (
        <span
          key={element.name}
          role="img"
          aria-label={WORDS.elementMark(WORDS.elements[element.name], WORDS.elementStates[element.state])}
          className="inline-flex items-center gap-0.5"
        >
          <span aria-hidden="true" className="text-footnote font-semibold text-secondary">
            {WORDS.letters[element.name]}
          </span>
          <StateMark state={MARKS[element.state]} />
        </span>
      ))}
    </span>
  );
}

function ElementLine({ element }: { element: MeatElement }) {
  const notFound = element.state === "not_found";
  return (
    <li className="flex items-start gap-2">
      <StateMark state={MARKS[element.state]} />
      <span className="flex min-h-6 min-w-0 flex-1 flex-wrap items-center gap-x-3 gap-y-0.5">
        <span className="min-w-17 flex-none text-subhead">
          {WORDS.elements[element.name]}
          {notFound ? null : <span className="sr-only">{`, ${WORDS.elementStates[element.state]}`}</span>}
        </span>
        {element.state === "met" && element.quote ? <QuoteButton quote={element.quote} /> : null}
        {notFound ? <span className="text-subhead text-warn-text">{WORDS.notFound}</span> : null}
        {notFound && element.quote ? <span className="text-footnote text-secondary">{`“${element.quote}”`}</span> : null}
      </span>
    </li>
  );
}

export function MeatQuotes({ id, elements, open }: { id: string; elements: MeatElement[]; open: boolean }) {
  return (
    <ul id={id} hidden={!open} className="m-0 flex list-none flex-col gap-1 p-0 pt-1">
      {elements.map((element) => (
        <ElementLine key={element.name} element={element} />
      ))}
    </ul>
  );
}
