import { expect, test } from "@playwright/test";
import { SIGNATURE_TEXT } from "../../src/components/shared/signature/strings";
import { REVIEW_TEXT } from "../../src/features/note-review/strings";
import { QUEUE_TEXT } from "../../src/features/queue/strings";
import { TODAY_TEXT } from "../../src/features/today/strings";
import { LANE_LABELS } from "../../src/lib/labels";
import { expectAccessible } from "../support/accessibility";
import { heading } from "../support/app";
import { moveToFinding } from "../support/keyboard";
import { seed, type Account } from "../support/seed";
import { signIn } from "../support/signIn";

interface CoderDay {
  coder: Account;
  notes: { patient: string; id: string }[];
}

const VISIT_KEY = "em";
const reasons = REVIEW_TEXT.override.reasons;

test("a coder decides findings by keyboard, edits billed codes, approves and moves to the next note", async ({ page }) => {
  const day = await seed<CoderDay>("coder-day");
  await signIn(page, day.coder);
  await expect(heading(page, TODAY_TEXT.title)).toBeVisible();

  await page.getByRole("link", { name: new RegExp(`^${LANE_LABELS.coder}\\s*,\\s*\\d`) }).click();
  await expect(page).toHaveURL(/\/queue\?lane=coder$/);
  await page.getByRole("link", { name: QUEUE_TEXT.reviewNext }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(new RegExp(day.notes.map((note) => note.patient).join("|")));
  const first = (await page.getByRole("heading", { level: 1 }).textContent()) ?? "";
  const next = day.notes.find((note) => note.patient !== first.trim());
  expect(next).toBeDefined();
  await expectAccessible(page);
  await expect(page.getByText(REVIEW_TEXT.hero.suggested)).toBeVisible();
  await page.getByRole("tab", { name: new RegExp(`^${REVIEW_TEXT.tabs.cdi}`) }).click();
  const meat = REVIEW_TEXT.cdi;
  const treated = meat.elementMark(meat.elements.treat, meat.elementStates.met);
  await expect(page.getByRole("button", { name: new RegExp(treated) }).first()).toBeVisible();
  const diabetes = page.getByRole("button", { name: new RegExp(`E11\\.65 .*${treated}.* ${meat.meatStates.met}$`) });
  await diabetes.click();
  await expect(diabetes).toHaveAttribute("aria-expanded", "true");
  await expect(page.getByRole("button", { name: `${REVIEW_TEXT.level.showQuote}: “increase metformin”` })).toBeVisible();
  await expectAccessible(page);
  await expect(page.getByRole("tab", { name: /^Audit/ })).toHaveCount(0);
  for (const name of [REVIEW_TEXT.tabs.cdi, REVIEW_TEXT.tabs.audit, REVIEW_TEXT.tabs.fix, REVIEW_TEXT.tabs.overview]) {
    const tab = page.getByRole("tab", { name: new RegExp(`^${name}`) });
    await tab.click();
    await expect(tab).toHaveAttribute("aria-selected", "true");
    await expectAccessible(page);
  }
  const readiness = page.getByRole("region", { name: REVIEW_TEXT.overview.readiness, exact: true });
  await readiness.scrollIntoViewIfNeeded();
  await expect(readiness.getByRole("list", { name: REVIEW_TEXT.readiness.requiredTitle })).toBeVisible();
  const audited = new URL(page.url());
  audited.searchParams.set("tab", "audit");
  await page.goto(audited.toString());
  await expect(page.getByRole("tab", { name: new RegExp(`^${REVIEW_TEXT.tabs.audit}`) })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("tabpanel").getByRole("list", { name: REVIEW_TEXT.readiness.requiredTitle })).toBeVisible();
  await page.getByRole("tab", { name: new RegExp(`^${REVIEW_TEXT.tabs.overview}`) }).click();

  const visit = await moveToFinding(page, VISIT_KEY);
  await expect(visit).toContainText("99213");
  await page.keyboard.press("j");
  await expect(visit).not.toHaveAttribute("aria-current", "true");
  await page.keyboard.press("k");
  await expect(visit).toHaveAttribute("aria-current", "true");

  await page.keyboard.press("n");
  const picker = page.getByRole("group", { name: new RegExp(`^${REVIEW_TEXT.override.label("")}`) });
  await expect(picker).toBeVisible();
  await expect(picker.getByRole("radio").first()).toBeFocused();
  await page.keyboard.press("1");
  await expect(picker.getByRole("radio", { name: reasons.documentation })).toBeChecked();
  await page.keyboard.press("Enter");
  await expect(visit).toContainText(REVIEW_TEXT.override.given(reasons.documentation));

  await page.keyboard.press("k");
  await expect(visit).toHaveAttribute("aria-current", "true");
  await page.keyboard.press("y");
  await expect(visit.getByRole("radio", { name: REVIEW_TEXT.choices.accept })).toHaveAttribute("aria-checked", "true");
  const problems = page.getByRole("button", { name: new RegExp(`^${REVIEW_TEXT.level.elements.problems}`) });
  await expect(problems).toHaveAttribute("aria-expanded", "true");
  await page.getByRole("tab", { name: new RegExp(`^${REVIEW_TEXT.tabs.cdi}`) }).click();
  const acceptSupported = page.getByRole("button", { name: REVIEW_TEXT.supported.accept });
  await expect(acceptSupported).toBeVisible();
  await page.keyboard.press("Shift+Y");
  await expect(acceptSupported).toBeHidden();

  await page.keyboard.press("e");
  const codes = page.getByRole("textbox", { name: REVIEW_TEXT.billed.label, exact: true });
  await codes.fill("99213, E11.65, I10");
  const billedReason = page.getByRole("group", { name: REVIEW_TEXT.override.label(REVIEW_TEXT.billed.subject) });
  await billedReason.getByRole("radio", { name: reasons.coding_guideline }).check();
  await page.getByRole("button", { name: REVIEW_TEXT.billed.save }).click();
  await expect(codes).toBeHidden();
  await expectAccessible(page);

  await page.keyboard.press("a");
  const signature = page.getByRole("dialog", { name: SIGNATURE_TEXT.addTitle });
  await expect(signature).toBeVisible();
  await expectAccessible(page);
  await signature.getByRole("radio", { name: SIGNATURE_TEXT.modes.typed }).click();
  await signature.getByRole("button", { name: SIGNATURE_TEXT.continue }).click();
  await signature.getByRole("button", { name: SIGNATURE_TEXT.adopt }).click();
  await expect(signature).toBeHidden();

  await expect(heading(page, next?.patient ?? "")).toBeVisible();
  await expect(page).toHaveURL(new RegExp(`/notes/${next?.id}`));
  await expect(page.getByText(REVIEW_TEXT.approvedToast(first.trim()))).toBeVisible();
});
