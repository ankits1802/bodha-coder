import { describe, expect, it } from "vitest";
import { formatWeekRange } from "@/lib/format";
import { queueBatchPath, queueFolderPath } from "@/lib/paths";
import { folderAround, folderKindFrom, folderKindParam, folderName, openFolder } from "../visitFolders";

describe("naming a week of visits", () => {
  it("names a week inside one month by its days", () => {
    expect(formatWeekRange("2026-11-16", "2026-11-22")).toBe("Nov 16 – 22, 2026");
  });

  it("names both months when a week crosses into the next", () => {
    expect(formatWeekRange("2026-11-30", "2026-12-06")).toBe("Nov 30 – Dec 6, 2026");
  });

  it("names both years when a week crosses into the next", () => {
    expect(formatWeekRange("2026-12-28", "2027-01-03")).toBe("Dec 28, 2026 – Jan 3, 2027");
  });

  it("keeps the days as they came when they are not dates", () => {
    expect(formatWeekRange("soon", "2026-11-22")).toBe("soon – 2026-11-22");
  });
});

describe("visit folders", () => {
  it("names a month folder by its month and a week folder by its days", () => {
    expect(folderName({ id: "2026-11", start: "2026-11-01", end: "2026-11-30" }, "month")).toBe("November 2026");
    expect(folderName({ id: "2026-11-16", start: "2026-11-16", end: "2026-11-22" }, "week")).toBe("Nov 16 – 22, 2026");
  });

  it("finds the month and the Monday to Sunday week a visit falls in", () => {
    expect(folderAround("2026-11-25", "month")).toEqual({ id: "2026-11", start: "2026-11-01", end: "2026-11-30" });
    expect(folderAround("2028-02-10", "month")).toEqual({ id: "2028-02", start: "2028-02-01", end: "2028-02-29" });
    expect(folderAround("2026-11-23", "week")).toEqual({ id: "2026-11-23", start: "2026-11-23", end: "2026-11-29" });
    expect(folderAround("2026-11-22", "week")).toEqual({ id: "2026-11-16", start: "2026-11-16", end: "2026-11-22" });
    expect(folderAround("2027-01-01", "week")).toEqual({ id: "2026-12-28", start: "2026-12-28", end: "2027-01-03" });
    expect(folderAround("not a day", "week")).toBeNull();
  });

  it("reads the grouping from the address, visit month when it names none it knows", () => {
    expect(folderKindFrom("week")).toBe("week");
    expect(folderKindFrom(null)).toBe("month");
    expect(folderKindFrom("year")).toBe("month");
    expect(folderKindParam("month")).toBeNull();
    expect(folderKindParam("week")).toBe("week");
  });

  it("opens the folder the address names while it is listed, else the newest, else none", () => {
    const listed = [{ id: "2026-11" }, { id: "2026-10" }];
    expect(openFolder("2026-10", listed)).toBe("2026-10");
    expect(openFolder("2025-01", listed)).toBe("2026-11");
    expect(openFolder("", listed)).toBe("2026-11");
    expect(openFolder("", [])).toBeNull();
  });

  it("builds the way back to a folder and keeps a batch path as it was", () => {
    expect(queueFolderPath("2026-11", { lane: "coder" })).toBe("/queue?lane=coder&folder=2026-11");
    expect(queueFolderPath("2026-11-23", { folders: "week", project: "project-1" })).toBe("/queue?project=project-1&folders=week&folder=2026-11-23");
    expect(queueBatchPath("run-1", { lane: "coder" })).toBe("/queue?lane=coder&batch=run-1");
    expect(queueBatchPath("run-1", { folders: "upload" })).toBe("/queue?folders=upload&batch=run-1");
  });
});
