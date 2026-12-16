let held: { question: string } | null = null;

export function holdPage(question: string): () => void {
  const hold = { question };
  held = hold;
  return () => {
    if (held === hold) held = null;
  };
}

export function mayLeave(): boolean {
  return held === null || window.confirm(held.question);
}
