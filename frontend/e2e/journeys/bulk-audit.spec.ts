import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import { SAMPLE_CHECK_TEXT } from "../../src/components/shared/sample-check/strings";
import { SHARED_TEXT } from "../../src/components/shared/strings";
import { AUDIT_TEXT } from "../../src/features/audit/strings";
import { REVIEW_TEXT } from "../../src/features/note-review/strings";
import { QUEUE_TEXT } from "../../src/features/queue/strings";
import { PROJECT_UPLOAD_TEXT } from "../../src/features/upload/projectStrings";
import { LEVEL_GROUP_LABELS } from "../../src/lib/labels";
import { expectAccessible } from "../support/accessibility";
import { heading, otherPerson } from "../support/app";
import { seed, type Account } from "../support/seed";
import { signIn } from "../support/signIn";

interface AuditDay {
  officer: Account;
  coder: Account;
  provider: { name: string };
  files: string[];
  patients: [string, string];
}

const PROJECT = "Synthetic chart review";
const READ_TIMEOUT = 120_000;
const review = AUDIT_TEXT.review;
const round = QUEUE_TEXT.round;

async function createProject(page: Page, day: AuditDay): Promise<string> {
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
  await expect(page.getByText(AUDIT_TEXT.project.progress(2, 2))).toBeVisible({ timeout: READ_TIMEOUT });
  return page.url();
}

async function confirmTheLevelCorrectSample(page: Page, correct: string): Promise<void> {
  const label = review.roundLabel(LEVEL_GROUP_LABELS.level_correct);
  await page.getByRole("list", { name: review.title }).getByRole("link", { name: new RegExp(label) }).click();
  await expect(page).toHaveURL(/\/queue\?project=[0-9a-f-]{36}&group=level_correct$/);
  const panel = page.getByRole("region", { name: round.label(LEVEL_GROUP_LABELS.level_correct) });
  await panel.getByRole("button", { name: round.draw }).click();
  await panel.getByRole("button", { name: SAMPLE_CHECK_TEXT.rightFor(correct) }).click();
  await expect(panel.getByText(SAMPLE_CHECK_TEXT.results.agreed)).toBeVisible();
  await expectAccessible(page);
  await panel.getByRole("button", { name: round.confirm(1, 1) }).click();
  await expect(panel.getByRole("status").filter({ hasText: round.confirmed({ approved: ["x"], skipped: [], more: false }) })).toBeVisible();
}

async function coderConfirmsTheBilledHigherNote(page: Page, day: AuditDay, higher: string): Promise<void> {
  await signIn(page, day.coder);
  await page.getByRole("link", { name: SHARED_TEXT.nav.audit }).click();
  await expect(page.getByRole("link", { name: AUDIT_TEXT.newProject })).toBeVisible();
  await page.getByRole("link", { name: PROJECT }).click();
  await page.getByRole("list", { name: review.title }).getByRole("link", { name: new RegExp(review.lanes.coder) }).click();
  await expect(page).toHaveURL(/\/queue\?project=[0-9a-f-]{36}&lane=coder$/);
  await expectAccessible(page);
  await page.getByRole("table", { name: QUEUE_TEXT.tableLabel }).getByRole("link", { name: higher }).click();
  await expect(page.getByText(SHARED_TEXT.audit.notContacted)).toBeVisible();
  await expect(page.getByRole("button", { name: REVIEW_TEXT.actions.askForAddendum })).toBeHidden();
  await expectAccessible(page);
  await page.getByRole("button", { name: /^Confirm audit level 99\d{3}/ }).click();
  await expect(page.getByText(REVIEW_TEXT.auditedToast(higher))).toBeVisible();
}

test("compliance starts a bulk audit, a sample and a coder confirm audit levels and the report shows them", async ({ page, browser }) => {
  const day = await seed<AuditDay>("audit-day");
  const [higher, correct] = day.patients;
  await signIn(page, day.officer);
  const projectUrl = await createProject(page, day);
  await expect(page.getByRole("region", { name: AUDIT_TEXT.project.figuresLabel })).toContainText(AUDIT_TEXT.project.revert);
  await expect(page.getByText(SHARED_TEXT.audit.notContacted)).toBeVisible();

  await confirmTheLevelCorrectSample(page, correct);
  const coder = await otherPerson(browser);
  await coderConfirmsTheBilledHigherNote(coder, day, higher);

  await page.goto(projectUrl);
  await expect(heading(page, PROJECT)).toBeVisible();
  await page.getByRole("radiogroup", { name: AUDIT_TEXT.notes.show }).getByRole("radio", { name: AUDIT_TEXT.notes.outcomes.all }).click();
  const table = page.getByRole("table", { name: AUDIT_TEXT.notes.tableLabel });
  const higherRow = table.getByRole("row", { name: new RegExp(higher) });
  await expect(higherRow).toContainText(AUDIT_TEXT.notes.statuses.billed_higher);
  await expect(higherRow).not.toContainText(AUDIT_TEXT.notes.notYetAudited);
  await expect(table.getByRole("row", { name: new RegExp(correct) })).toContainText(AUDIT_TEXT.notes.statuses.level_correct);
  await expect(table).not.toContainText(AUDIT_TEXT.notes.notYetAudited);
  await expect(page.getByRole("region", { name: AUDIT_TEXT.project.figuresLabel })).toContainText(AUDIT_TEXT.project.audited);
  await table.getByRole("button", { name: new RegExp(`^${AUDIT_TEXT.notes.detailsFor(higher, "")}`) }).click();
  await expect(page.getByRole("link", { name: AUDIT_TEXT.notes.open })).toBeVisible();
  await expectAccessible(page);

  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: AUDIT_TEXT.project.download }).click();
  const report = await download;
  expect(report.suggestedFilename()).toMatch(/^bodha-audit-.*\.csv$/);
  const text = readFileSync(await report.path(), "utf-8");
  expect(text).toContain("Audited level");
  expect(text).toContain("summary,notes_audited,2");
  expect(text).not.toContain("not yet audited");
});
