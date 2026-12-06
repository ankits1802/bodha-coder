export const NOTE_PDF_TEXT = {
  noteView: { label: "Note view", text: "Text", pdf: "PDF" },
  pdf: {
    pages: "PDF pages",
    loading: "Loading the PDF",
    openInNewTab: "Open in new tab",
    failed: "The PDF could not be shown.",
    scan: "This PDF is a scan, so highlights show in Text view",
    unplaced: (count: number) => (count === 1 ? "1 quote could not be placed on the PDF" : `${count} quotes could not be placed on the PDF`),
    showAll: (count: number) => `Show all ${count}`,
    showFewer: "Show fewer",
  },
} as const;
