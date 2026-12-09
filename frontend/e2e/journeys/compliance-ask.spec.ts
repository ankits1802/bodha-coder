import { expect, test } from "@playwright/test";
import { COMPLIANCE_TEXT } from "../../src/features/compliance/strings";
import { REVIEW_TEXT } from "../../src/features/note-review/strings";
import { expectAccessible } from "../support/accessibility";
import { heading } from "../support/app";
import { seed, type Account } from "../support/seed";
import { signIn } from "../support/signIn";

interface ComplianceDay {
  officer: Account;
  provider: { name: string; email: string };
  note: { patient: string; id: string };
}

test("compliance asks the provider for an addendum, sees the request wait on the provider and withdraws it", async ({ page }) => {
  const day = await seed<ComplianceDay>("compliance-day");
  await signIn(page, day.officer);
  await expect(heading(page, COMPLIANCE_TEXT.title)).toBeVisible();
  const featured = page.getByRole("article", { name: day.note.patient });
  await expect(featured).toBeVisible();
  await expectAccessible(page);

  await featured.getByRole("link", { name: COMPLIANCE_TEXT.askForAddendum }).click();
  const ask = page.getByRole("dialog", { name: REVIEW_TEXT.askDialog.title(day.provider.name) });
  await expect(ask).toBeVisible();
  await expectAccessible(page);
  await ask.getByRole("button", { name: REVIEW_TEXT.askDialog.send(1) }).click();
  await expect(page.getByRole("status").filter({ hasText: REVIEW_TEXT.complianceDone.ask })).toBeVisible();
  await expect(heading(page, COMPLIANCE_TEXT.title)).toBeVisible();
  await expect(page.getByRole("article", { name: day.note.patient })).toBeHidden();

  await page.goto(`/notes/${day.note.id}`);
  await expect(heading(page, day.note.patient)).toBeVisible();
  await page.getByRole("tab", { name: new RegExp(`^${REVIEW_TEXT.tabs.questions}`) }).click();
  await expect(page.getByText(REVIEW_TEXT.questions.requestStatus.sent)).toBeVisible();
  await expect(page.getByRole("button", { name: /^Remind after / })).toBeDisabled();
  await expect(page.getByRole("button", { name: REVIEW_TEXT.questions.cancelRequest })).toBeVisible();
  await expectAccessible(page);

  await page.getByRole("button", { name: REVIEW_TEXT.questions.cancelRequest }).click();
  await expect(page.getByText(REVIEW_TEXT.questions.requestStatus.cancelled, { exact: true })).toBeVisible();
});
