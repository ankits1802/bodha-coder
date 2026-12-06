import { expect, test, type Locator } from "@playwright/test";
import { NOTE_PDF_TEXT } from "../../src/components/shared/note-pdf/strings";
import { PDF_VIEW_TEXT } from "../../src/components/shared/pdf-view/strings";
import { ZOOM_STEPS } from "../../src/components/shared/pdf-view/zoom";
import { TODAY_TEXT } from "../../src/features/today/strings";
import { notePath } from "../../src/lib/paths";
import { expectAccessible } from "../support/accessibility";
import { heading } from "../support/app";
import { seed, type Account } from "../support/seed";
import { signIn } from "../support/signIn";

interface CoderDay {
  coder: Account;
  notes: { patient: string; id: string }[];
}

const POLICY_REFUSAL = /Content Security Policy|Refused to (create|load|execute|compile)/i;

function inkOn(canvas: Locator): Promise<boolean> {
  return canvas.evaluate((element) => {
    if (!(element instanceof HTMLCanvasElement) || element.width === 0) return false;
    const pixels = element.getContext("2d")?.getImageData(0, 0, element.width, element.height).data ?? [];
    for (let index = 0; index < pixels.length; index += 4) {
      if ((pixels[index] ?? 255) < 128) return true;
    }
    return false;
  });
}

test("a coder reads the original PDF beside the findings, drawn by the worker the policy allows", async ({ page }) => {
  const refusals: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error" && POLICY_REFUSAL.test(message.text())) refusals.push(message.text());
  });
  const day = await seed<CoderDay>("coder-day");
  const [note] = day.notes;
  expect(note).toBeDefined();
  await signIn(page, day.coder);
  await expect(heading(page, TODAY_TEXT.title)).toBeVisible();

  await page.goto(notePath(note?.id ?? ""));
  const pages = page.getByRole("region", { name: NOTE_PDF_TEXT.pdf.pages });
  const canvas = pages.getByRole("img", { name: PDF_VIEW_TEXT.page(1, 1) });
  await expect(canvas).toBeVisible();
  await expect.poll(() => inkOn(canvas)).toBe(true);
  await expect(page.getByRole("radio", { name: NOTE_PDF_TEXT.noteView.pdf })).toBeChecked();
  await expect(page.getByText(NOTE_PDF_TEXT.pdf.failed)).toHaveCount(0);
  await expectAccessible(page);

  const shown = page.getByRole("group", { name: PDF_VIEW_TEXT.controls }).getByText(/^\d+%$/);
  const fitted = Number.parseInt((await shown.textContent()) ?? "", 10);
  const larger = ZOOM_STEPS.find((step) => step > fitted + 0.5);
  await page.getByRole("button", { name: PDF_VIEW_TEXT.zoomIn }).click();
  await expect(shown).toHaveText(PDF_VIEW_TEXT.percent(larger ?? fitted));
  await expect.poll(() => inkOn(canvas)).toBe(true);

  await page.getByRole("radio", { name: NOTE_PDF_TEXT.noteView.text }).click();
  await expect(pages).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole("radio", { name: NOTE_PDF_TEXT.noteView.text })).toBeChecked();
  expect(refusals).toEqual([]);
});
