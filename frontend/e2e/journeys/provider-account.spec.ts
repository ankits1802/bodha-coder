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

test("a provider signs in, answers from My notes and reaches nothing else", async ({ page }) => {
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
  await expect(visit.getByRole("region", { name: RESPOND_TEXT.missing.title })).toBeVisible();
  await expectAccessible(page);
  await visit.getByRole("button", { name: new RegExp(`^${RESPOND_TEXT.questions} · `) }).click();
  await visit.getByRole("radio", { name: "Controlled", exact: true }).check({ force: true });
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
