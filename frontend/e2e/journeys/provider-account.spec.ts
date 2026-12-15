import { expect, test } from "@playwright/test";
import { NOTE_PDF_TEXT } from "../../src/components/shared/note-pdf/strings";
import { PDF_VIEW_TEXT } from "../../src/components/shared/pdf-view/strings";
import { SHARED_TEXT } from "../../src/components/shared/strings";
import { SIGNATURE_TEXT } from "../../src/components/shared/signature/strings";
import { MY_NOTES_TEXT } from "../../src/features/my-notes/strings";
import { RESPOND_TEXT } from "../../src/features/respond/strings";
import { expectAccessible } from "../support/accessibility";
import { heading } from "../support/app";
import { seed, type Account } from "../support/seed";
import { signIn } from "../support/signIn";

interface ProviderAccountDay {
  practice: string;
  provider: Account;
  note: { patient: string; id: string };
}

const ATTESTATION = "This is clinically accurate";
const FINDING_WORDS = "Please review and document, if it applies to this visit";
const GAP_LEAD = "Please document any further detail you can confirm about these diagnoses:";
const FINDING_LEAD = "Please review and document, if they apply to this visit:";
const FINDING_TITLE = "Reason for the follow-up interval not stated";

test("a provider signs in, answers an item, marks one as not applying and reaches nothing else", async ({ page }) => {
  const day = await seed<ProviderAccountDay>("provider-account-day");
  await signIn(page, day.provider);
  await expect(heading(page, MY_NOTES_TEXT.title)).toBeVisible();
  await expectAccessible(page);

  const navigation = page.getByRole("navigation").first();
  await expect(navigation.getByRole("link", { name: SHARED_TEXT.nav.myNotes })).toBeVisible();
  await expect(page.getByRole("link", { name: SHARED_TEXT.nav.queue })).toHaveCount(0);

  const needsYou = page.getByRole("region", { name: MY_NOTES_TEXT.needsYou });
  await needsYou.getByRole("link").first().click();
  await expect(heading(page, RESPOND_TEXT.noteTitle)).toBeVisible();
  const visit = page.getByRole("region", { name: /^Visit / });
  await expect(visit).toBeVisible();
  const note = page.getByRole("region", { name: RESPOND_TEXT.yourNote });
  await expect(note.getByRole("group", { name: PDF_VIEW_TEXT.controls })).toBeVisible();
  await expect(note.getByRole("region", { name: NOTE_PDF_TEXT.pdf.pages }).getByRole("img", { name: /^Page 1 of / })).toBeVisible();
  await expect(note.getByText(NOTE_PDF_TEXT.pdf.failed)).toHaveCount(0);
  const fixes = visit.getByRole("region", { name: RESPOND_TEXT.fixes.title });
  await expect(fixes.getByRole("list").first().locator(":scope > li")).toHaveCount(3);
  await expect(fixes).toContainText(GAP_LEAD);
  await expect(fixes).toContainText(FINDING_LEAD);
  await expect(fixes).toContainText(FINDING_TITLE);
  await expect(fixes).not.toContainText(FINDING_WORDS);
  await expectAccessible(page);
  await visit.getByRole("button", { name: new RegExp(`^${RESPOND_TEXT.questions} · `) }).click();
  await visit.getByRole("radio", { name: "Controlled", exact: true }).check({ force: true });
  await visit
    .getByRole("group", { name: `2. ${FINDING_TITLE}` })
    .getByRole("textbox", { name: RESPOND_TEXT.otherAnswer })
    .fill("Recheck the A1c and blood pressure at the follow-up visit.");
  await visit.getByRole("group", { name: /^1\. / }).getByRole("checkbox", { name: RESPOND_TEXT.notApplicable }).check();
  await expect(visit.getByRole("button", { name: `${RESPOND_TEXT.questions} · ${RESPOND_TEXT.questionsLeft(0)}` })).toBeVisible();
  await expect(visit.getByRole("region", { name: RESPOND_TEXT.previewTitle })).toContainText("Recheck the A1c");
  await page.getByRole("radio", { name: SIGNATURE_TEXT.modes.typed }).click();
  await page.getByRole("checkbox", { name: ATTESTATION }).check();
  await page.getByRole("button", { name: RESPOND_TEXT.signAll(1) }).click();
  await expect(page.getByRole("heading", { name: RESPOND_TEXT.signedTitle(1) })).toBeVisible();

  await page.goto("/my-notes");
  await expect(page.getByRole("region", { name: MY_NOTES_TEXT.needsYou })).toContainText(MY_NOTES_TEXT.nothingNeedsYou);

  await page.goto("/queue");
  await expect(page).toHaveURL(/\/my-notes$/);
  await expect(heading(page, MY_NOTES_TEXT.title)).toBeVisible();
});
