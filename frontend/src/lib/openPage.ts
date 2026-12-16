export function openPage(path: string): void {
  window.location.assign(path);
}

export function replacePage(path: string): void {
  window.location.replace(path);
}

export function reloadPage(): void {
  window.location.reload();
}
