interface Hold {
  question: string;
  letGo: () => void;
}

let held: Hold | null = null;

export function holdPage(question: string, letGo: () => void = () => undefined): () => void {
  const hold = { question, letGo };
  held = hold;
  return () => {
    if (held === hold) held = null;
  };
}

export function mayLeave(): boolean {
  return held === null || window.confirm(held.question);
}

export function letPageGo(): void {
  held?.letGo();
}
