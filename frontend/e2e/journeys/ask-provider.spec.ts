import { expect, test } from "@playwright/test";
import { SIGNATURE_TEXT } from "../../src/components/shared/signature/strings";
import { REVIEW_TEXT } from "../../src/features/note-review/strings";
import { RESPOND_TEXT } from "../../src/features/respond/strings";
import { TODAY_TEXT } from "../../src/features/today/strings";
import { expectAccessible } from "../support/accessibility";
import { heading, otherPerson, untilShown } from "../support/app";
import { asksProvider, linkIn, nextMessage } from "../support/mailbox";
import { seed, type Account } from "../support/seed";
import { signIn } from "../support/signIn";

interface ProviderDay {
  practice: string;
  coder: Account;
  provider: { name: string; email: string };
  note: { patient: string; id: string };
}

const ATTESTATION = "This is clinically accurate";
const MATCHES_HEADLINE = "Matches the note";
const CODE = new RegExp("\\b(\\d{6})\\b");
const SHORT_SCREEN = { width: 390, height: 520 };
const PHONE = { width: 390, height: 844 };

test("the coder asks the provider, who signs an addendum on a phone that the note is read again with", async ({ page, browser }) => {
  const day = await seed<ProviderDay>("provider-day");
  await signIn(page, day.coder);
  await expect(heading(page, TODAY_TEXT.title)).toBeVisible();

  await page.goto(`/notes/${day.note.id}?lane=provider&reason=questions`);
  await expect(heading(page, day.note.patient)).toBeVisible();
  const screen = page.viewportSize();
  await page.setViewportSize(SHORT_SCREEN);
  await page.keyboard.press("q");
  const ask = page.getByRole("dialog", { name: REVIEW_TEXT.askDialog.title(day.provider.name) });
  await expect(ask).toBeVisible();
  const send = ask.getByRole("button", { name: REVIEW_TEXT.askDialog.send(1) });
  await expect(send).toBeInViewport();
  if (screen) await page.setViewportSize(screen);
  await expectAccessible(page);
  await send.click();
  await expect(ask).toBeHidden();
  await page.getByRole("tab", { name: new RegExp(`^${REVIEW_TEXT.tabs.questions}`) }).click();
  await expect(page).toHaveURL(/[?&]tab=questions/);
  await expect(page.getByText(REVIEW_TEXT.questions.requestStatus.sent)).toBeVisible();

  const questions = await nextMessage(day.provider.email, asksProvider(day.practice));
  expect(questions.subject).toBe(`1 visit note needs your answers - ${day.practice}`);
  expect(questions.body).toContain(`Hello ${day.provider.name},`);
  expect(questions.body).not.toContain(day.note.patient);
  const link = linkIn(questions, "/respond");
  const provider = await otherPerson(browser);
  await provider.setViewportSize(PHONE);
  await provider.goto(link);
  await expect(provider.getByRole("heading", { name: RESPOND_TEXT.verifyTitle })).toBeVisible();
  await expectAccessible(provider);
  await provider.getByRole("button", { name: RESPOND_TEXT.sendCode }).click();
  const codeMessage = await nextMessage(day.provider.email, (message) => message.subject === "Your verification code");
  const remember = provider.getByRole("checkbox", { name: RESPOND_TEXT.rememberDevice });
  await expect(remember).not.toBeChecked();
  await remember.check();
  await provider.getByLabel(RESPOND_TEXT.digitLabel(1), { exact: true }).fill(codeMessage.body.match(CODE)?.[1] ?? "");

  const visit = provider.getByRole("region", { name: /^Visit / });
  await expect(visit).toBeVisible();
  await expect(visit.getByRole("region", { name: RESPOND_TEXT.missing.title })).toBeVisible();
  await expectAccessible(provider);
  await visit.getByRole("button", { name: new RegExp(`^${RESPOND_TEXT.questions} · `) }).click();
  await visit.getByRole("radio", { name: "Controlled", exact: true }).check({ force: true });
  await expect(visit.getByRole("region", { name: RESPOND_TEXT.previewTitle })).toContainText("Late entry by");
  await provider.getByRole("radio", { name: SIGNATURE_TEXT.modes.typed }).click();
  await provider.getByRole("checkbox", { name: ATTESTATION }).check();
  await provider.getByRole("button", { name: RESPOND_TEXT.signAll(1) }).click();
  await expect(provider.getByRole("heading", { name: RESPOND_TEXT.signedTitle(1) })).toBeVisible();
  await expectAccessible(provider);

  await provider.goto("about:blank");
  await provider.goto(link);
  await expect(provider.getByRole("heading", { name: RESPOND_TEXT.signedSection })).toBeVisible();
  await expect(provider.getByRole("button", { name: RESPOND_TEXT.sendCode })).toBeHidden();
  await provider.context().close();

  await untilShown(page, async () => {
    await expect(page.getByText(MATCHES_HEADLINE).first()).toBeVisible({ timeout: 2_000 });
  });
  const visitNote = page.getByRole("region", { name: REVIEW_TEXT.notePanel });
  await expect(visitNote.getByRole("heading", { name: new RegExp(`^${REVIEW_TEXT.addendumHeading("")}`) })).toBeVisible();
  await expect(page.getByText(REVIEW_TEXT.questions.requestStatus.answered).first()).toBeVisible();
  await expectAccessible(page);
});
