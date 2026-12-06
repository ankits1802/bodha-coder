import { describe, expect, it } from "vitest";
import { draftFrom, isChanged, settingsFrom, specialtyError, specialtyList, windowErrors, withNewWindow } from "../repeatVisitDraft";

const DEFAULTS = {
  windows: [
    { visits: 4, days: 7 },
    { visits: 6, days: 30 },
    { visits: 10, days: 90 },
  ],
  skip_specialties: ["Cardiology", "Surgery, General"],
  include_facility_rounds: false,
  copied_text_days: 90,
};

describe("repeat visit windows", () => {
  it("reads the saved windows as rows and the specialties one per line", () => {
    const draft = draftFrom(DEFAULTS);
    expect(draft.windows).toEqual([
      { id: 0, visits: "4", days: "7" },
      { id: 1, visits: "6", days: "30" },
      { id: 2, visits: "10", days: "90" },
    ]);
    expect(draft.specialties).toBe("Cardiology\nSurgery, General");
    expect(draft.facilityRounds).toBe(false);
    expect(isChanged(draft, DEFAULTS)).toBe(false);
  });

  it("adds an empty row with an id no other row has", () => {
    expect(withNewWindow([{ id: 4, visits: "3", days: "7" }])).toEqual([
      { id: 4, visits: "3", days: "7" },
      { id: 5, visits: "", days: "" },
    ]);
  });

  it("needs 2 to 50 visits and 1 to 365 days, each window with its own days", () => {
    const errors = windowErrors([
      { id: 0, visits: "3", days: "7" },
      { id: 1, visits: "1", days: "366" },
      { id: 2, visits: "51", days: "0" },
      { id: 3, visits: "4", days: "7" },
      { id: 4, visits: "2.5", days: "" },
      { id: 5, visits: "50", days: "365" },
    ]);
    expect(Object.fromEntries(errors)).toEqual({
      1: { visits: "2 to 50 visits", days: "1 to 365 days" },
      2: { visits: "2 to 50 visits", days: "1 to 365 days" },
      3: { days: "Another window has these days" },
      4: { visits: "2 to 50 visits", days: "1 to 365 days" },
    });
  });

  it("takes one specialty per line, keeps a comma inside a name and refuses one listed twice in any case", () => {
    expect(specialtyList(" Cardiology\r\nSurgery, General \n\n")).toEqual(["Cardiology", "Surgery, General"]);
    expect(specialtyError("Cardiology\nNephrology")).toBeNull();
    expect(specialtyError("Cardiology\ncardiology")).toBe("List each specialty once");
    expect(specialtyError("x".repeat(81))).toBe("Keep each specialty to 80 characters");
    expect(specialtyError(Array.from({ length: 21 }, (_, index) => `Specialty ${index}`).join("\n"))).toBe("List up to 20 specialties");
  });

  it("builds the settings to save only when every row is valid", () => {
    const draft = { windows: [{ id: 0, visits: " 4 ", days: "14" }], specialties: "Cardiology\nSurgery, General", facilityRounds: true };
    expect(settingsFrom(draft)).toEqual({
      windows: [{ visits: 4, days: 14 }],
      skip_specialties: ["Cardiology", "Surgery, General"],
      include_facility_rounds: true,
    });
    expect(settingsFrom({ ...draft, windows: [{ id: 0, visits: "", days: "14" }] })).toBeNull();
    expect(settingsFrom({ windows: [], specialties: "", facilityRounds: false })).toEqual({ windows: [], skip_specialties: [], include_facility_rounds: false });
    expect(isChanged(draft, DEFAULTS)).toBe(true);
    expect(isChanged({ ...draftFrom(DEFAULTS), facilityRounds: true }, DEFAULTS)).toBe(true);
  });
});
