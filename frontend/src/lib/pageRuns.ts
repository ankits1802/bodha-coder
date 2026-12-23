export function pageRuns(pages: readonly number[]): string {
  const runs: [number, number][] = [];
  for (const page of [...pages].sort((first, second) => first - second)) {
    const last = runs.at(-1);
    if (last && last[1] === page - 1) last[1] = page;
    else runs.push([page, page]);
  }
  return runs.map(([from, to]) => (from === to ? String(from) : `${from}–${to}`)).join(", ");
}
