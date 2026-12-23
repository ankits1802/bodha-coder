interface Hold {
  question: string;
  letGo: () => void;
}

let holds: readonly Hold[] = [];
const answers = new WeakMap<Event, boolean>();

export function holdPage(question: string, letGo: () => void = () => undefined): () => void {
  const hold = { question, letGo };
  holds = [...holds, hold];
  return () => {
    holds = holds.filter((other) => other !== hold);
  };
}

export function mayLeave(): boolean {
  const latest = holds.at(-1);
  return latest === undefined || window.confirm(latest.question);
}

export function mayLeaveOn(event: Event): boolean {
  const answer = answers.get(event) ?? mayLeave();
  answers.set(event, answer);
  return answer;
}

export function letPageGo(): void {
  holds.forEach((hold) => hold.letGo());
}
