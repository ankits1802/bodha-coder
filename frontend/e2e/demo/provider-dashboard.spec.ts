import { expect, test, type Page } from "@playwright/test";
import { SIGNATURE_TEXT } from "../../src/components/shared/signature/strings";
import { MY_NOTES_TEXT } from "../../src/features/my-notes/strings";
import { RESPOND_TEXT } from "../../src/features/respond/strings";
import { heading } from "../support/app";
import { seed, type Account } from "../support/seed";
import { signIn } from "../support/signIn";

interface ProviderAccountDay {
  provider: Account;
}

const ATTESTATION = "This is clinically accurate";
const GAP_WORDS = "Please document any further detail you can confirm about";
const FINDING_WORDS = "Please review and document, if it applies to this visit";
const BEAT_MS = 1_800;

async function beat(page: Page, times = 1): Promise<void> {
  await page.waitForTimeout(BEAT_MS * times);
}

test("the provider dashboard, from sign-in to a signed addendum", async ({ page }) => {
  test.setTimeout(180_000);
  const day = await seed<ProviderAccountDay>("provider-account-day");
  await signIn(page, day.provider);
  await expect(heading(page, MY_NOTES_TEXT.title)).toBeVisible();
  await beat(page, 2);

  await page.getByRole("region", { name: MY_NOTES_TEXT.needsYou }).getByRole("link").first().click();
  await expect(heading(page, RESPOND_TEXT.noteTitle)).toBeVisible();
  const visit = page.getByRole("region", { name: /^Visit / });
  await beat(page, 2);
  const fixes = visit.getByRole("region", { name: RESPOND_TEXT.fixes.title });
  await fixes.scrollIntoViewIfNeeded();
  await expect(fixes.getByRole("listitem")).toHaveCount(3);
  await beat(page, 2);

  await visit.getByRole("button", { name: new RegExp(`^${RESPOND_TEXT.questions} · `) }).click();
  await beat(page);
  await visit.getByRole("radio", { name: "Controlled", exact: true }).check({ force: true });
  await beat(page);
  const finding = visit.getByRole("group", { name: new RegExp(FINDING_WORDS) });
  await finding.scrollIntoViewIfNeeded();
  await finding.getByRole("textbox", { name: RESPOND_TEXT.otherAnswer }).pressSequentially("Recheck the A1c and blood pressure at the follow-up visit.", { delay: 30 });
  await beat(page);
  const gap = visit.getByRole("group", { name: new RegExp(GAP_WORDS) });
  await gap.scrollIntoViewIfNeeded();
  await gap.getByRole("checkbox", { name: RESPOND_TEXT.notApplicable }).check();
  await beat(page, 2);
  await visit.getByRole("region", { name: RESPOND_TEXT.previewTitle }).scrollIntoViewIfNeeded();
  await expect(visit.getByRole("region", { name: RESPOND_TEXT.previewTitle })).toContainText("Recheck the A1c");
  await beat(page, 2);
  await page.getByRole("radio", { name: SIGNATURE_TEXT.modes.typed }).click();
  await page.getByRole("checkbox", { name: ATTESTATION }).check();
  await beat(page);
  await page.getByRole("button", { name: RESPOND_TEXT.signAll(1) }).click();
  await expect(page.getByRole("heading", { name: RESPOND_TEXT.signedTitle(1) })).toBeVisible();
  await beat(page, 2);

  await page.goto("/my-notes");
  await expect(page.getByRole("region", { name: MY_NOTES_TEXT.needsYou })).toContainText(MY_NOTES_TEXT.nothingNeedsYou);
  await beat(page, 2);
});
