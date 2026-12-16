export const UI_TEXT = {
  select: {
    search: "Search",
    noMatches: "No matches",
  },
  date: {
    choose: "Choose date",
    chooseFor: (label: string) => `Choose ${label.toLowerCase()}`,
    previousMonth: "Previous month",
    nextMonth: "Next month",
    month: "Month",
    year: "Year",
    today: "Today",
    unread: "Not a date",
    outside: (first: string | null, last: string | null) =>
      first && last ? `Choose a day from ${first} to ${last}` : first ? `Choose a day on or after ${first}` : `Choose a day on or before ${last}`,
  },
} as const;
