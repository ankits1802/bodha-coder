export function carriesToken(): boolean {
  const raw = window.location.hash.slice(1);
  return raw !== "" && document.getElementById(raw) === null;
}

export function decodedFragment(): string | null {
  const raw = window.location.hash.slice(1);
  try {
    return raw ? decodeURIComponent(raw) : null;
  } catch {
    return null;
  }
}

export function hideFragment(): void {
  if (!window.location.hash) return;
  window.history.replaceState(window.history.state, "", `${window.location.pathname}${window.location.search}`);
}
