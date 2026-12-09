export const PDF_VIEW_TEXT = {
  controls: "PDF controls",
  zoomOut: "Zoom out",
  zoomIn: "Zoom in",
  percent: (percent: number) => `${percent}%`,
  fitWidth: "Fit width",
  page: (page: number, count: number) => `Page ${page} of ${count}`,
  pageFailed: "This page could not be shown",
  partOfQuote: (words: string) => `${words}, part of the quote`,
} as const;
