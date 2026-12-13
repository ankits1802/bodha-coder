import { expect, test } from "@playwright/test";
import { SHARED_TEXT } from "../../src/components/shared/strings";
import { AUDIT_TEXT } from "../../src/features/audit/strings";
import { REVIEW_TEXT } from "../../src/features/note-review/strings";
import { PROJECT_UPLOAD_TEXT } from "../../src/features/upload/projectStrings";
import { expectAccessible } from "../support/accessibility";
import { heading, untilShown } from "../support/app";
import { seed, type Account } from "../support/seed";
import { signIn } from "../support/signIn";

interface AuditDay {
  officer: Account;
  provider: { name: string };
  files: string[];
  patients: [string, string];
}

const PROJECT = "Synthetic chart review";

test("compliance starts a bulk audit, reads the provider's past notes and downloads the report", async ({ page }) => {
  const day = await seed<AuditDay>("audit-day");
  const [higher] = day.patients;
  await signIn(page, day.officer);
  await page.getByRole("link", { name: SHARED_TEXT.nav.audit }).click();
  await expect(heading(page, AUDIT_TEXT.title)).toBeVisible();
  await expect(page.getByText(AUDIT_TEXT.empty)).toBeVisible();
  await expectAccessible(page);

  await page.getByRole("link", { name: AUDIT_TEXT.newProject }).click();
  await expect(heading(page, PROJECT_UPLOAD_TEXT.newTitle)).toBeVisible();
  await page.getByLabel(PROJECT_UPLOAD_TEXT.form.name, { exact: true }).fill(PROJECT);
  await page.getByRole("textbox", { name: PROJECT_UPLOAD_TEXT.form.from, exact: true }).fill("1 Jan 2026");
  await page.keyboard.press("Tab");
  await page.getByRole("textbox", { name: PROJECT_UPLOAD_TEXT.form.to, exact: true }).fill("25 Nov 2026");
  await page.keyboard.press("Tab");
  const chooser = page.waitForEvent("filechooser");
  await page.getByRole("button", { name: PROJECT_UPLOAD_TEXT.files.files }).click();
  await (await chooser).setFiles(day.files);

  const folders = page.getByRole("list", { name: PROJECT_UPLOAD_TEXT.files.listLabel });
  await expect(folders.getByRole("listitem").filter({ hasText: PROJECT_UPLOAD_TEXT.files.looseFiles })).toContainText(PROJECT_UPLOAD_TEXT.files.states.ready);
  await expect(page.getByText(SHARED_TEXT.audit.notContacted)).toBeVisible();
  await expectAccessible(page);
  await page.getByRole("button", { name: PROJECT_UPLOAD_TEXT.start.create(2) }).click();

  await expect(heading(page, PROJECT)).toBeVisible();
  await expect(page).toHaveURL(/\/audit\/[0-9a-f-]{36}$/);
  await untilShown(page, async () => {
    await expect(page.getByText(AUDIT_TEXT.project.progress(2, 2))).toBeVisible({ timeout: 2_000 });
  });
  await expect(page.getByRole("region", { name: AUDIT_TEXT.project.figuresLabel })).toContainText(AUDIT_TEXT.project.revert);
  await expect(page.getByText(SHARED_TEXT.audit.notContacted)).toBeVisible();

  await page.getByRole("radiogroup", { name: AUDIT_TEXT.notes.show }).getByRole("radio", { name: AUDIT_TEXT.notes.outcomes.all }).click();
  const table = page.getByRole("table", { name: AUDIT_TEXT.notes.tableLabel });
  await expect(table.getByRole("link", { name: higher, exact: true })).toBeVisible();
  await table.getByRole("button", { name: new RegExp(`^${AUDIT_TEXT.notes.detailsFor(higher, "")}`) }).click();
  await expect(page.getByRole("link", { name: AUDIT_TEXT.notes.open })).toBeVisible();
  await expectAccessible(page);

  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: AUDIT_TEXT.project.download }).click();
  expect((await download).suggestedFilename()).toMatch(/^bodha-audit-.*\.csv$/);

  await page.getByRole("link", { name: AUDIT_TEXT.notes.open }).click();
  await expect(page.getByText(SHARED_TEXT.audit.notContacted)).toBeVisible();
  await expect(page.getByRole("button", { name: REVIEW_TEXT.actions.askForAddendum })).toBeHidden();
});
