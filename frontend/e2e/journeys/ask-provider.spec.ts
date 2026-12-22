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
const GAP_WORDS = "Please document any further detail you can confirm about";
const FINDING_WORDS = "Please review and document, if it applies to this visit";
const GAP_LEAD = "Please document any further detail you can confirm about these diagnoses:";
const FINDING_LEAD = "Please review and document, if they apply to this visit:";
const FINDING_TITLE = "Reason for the follow-up interval not stated";
const MATCHES_HEADLINE = "Matches the note";
const CODE = new RegExp("\\b(\\d{6})\\b");
const SHORT_SCREEN = { width: 390, height: 520 };
const PHONE = { width: 390, height: 844 };

test("the coder asks the provider, who signs an addendum on a phone that the note is read again with", async ({ page, browser }) => {
  const day = await seed<ProviderDay>("provider-day");
  await signIn(page, day.coder);
  await expect(heading(page, TODAY_TEXT.title)).toBeVisible();

  await page.goto(`/notes/${day.note.id}?lane=provider&reason=questions&tab=fix`);
  await expect(heading(page, day.note.patient)).toBeVisible();
  const specificity = page.getByRole("region", { name: REVIEW_TEXT.fix.groups.specificity, exact: true });
  const findings = page.getByRole("region", { name: REVIEW_TEXT.fix.groups.finding, exact: true });
  await expect(specificity).toBeVisible();
  await findings.scrollIntoViewIfNeeded();
  await expect(findings.getByRole("button", { name: new RegExp(`^${REVIEW_TEXT.fix.groups.finding}`) })).toHaveAttribute("aria-expanded", "true");
  await expect(findings).toBeVisible();
  await expect(specificity.getByText(GAP_LEAD, { exact: true })).toBeVisible();
  await expect(findings.getByText(FINDING_LEAD, { exact: true })).toBeVisible();
  await expect(findings.getByRole("heading", { level: 4, name: new RegExp(`^${FINDING_TITLE}`) })).toBeVisible();
  const leaveGap = page.getByRole("button", { name: new RegExp(`^${REVIEW_TEXT.fix.leaveOutLabel(GAP_WORDS)}`) });
  await leaveGap.click();
  await expect(leaveGap).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByText(REVIEW_TEXT.fix.included(2, 3))).toBeVisible();
  await page.reload();
  await expect(leaveGap).toHaveAttribute("aria-pressed", "true");
  await expect(page).not.toHaveURL(/[?&]leave=/);
  await leaveGap.click();
  await expect(leaveGap).toHaveAttribute("aria-pressed", "false");
  await expect(page.getByText(REVIEW_TEXT.fix.included(3, 3))).toBeVisible();

  const screen = page.viewportSize();
  await page.setViewportSize(SHORT_SCREEN);
  await page.keyboard.press("q");
  const ask = page.getByRole("dialog", { name: REVIEW_TEXT.askDialog.title(day.provider.name) });
  await expect(ask).toBeVisible();
  await expect(ask.getByRole("textbox", { name: REVIEW_TEXT.askDialog.wording(2) })).toHaveValue(new RegExp(`^${GAP_WORDS}`));
  await expect(ask.getByRole("textbox", { name: REVIEW_TEXT.askDialog.wording(3) })).toHaveValue(new RegExp(`^${FINDING_WORDS}`));
  const send = ask.getByRole("button", { name: REVIEW_TEXT.askDialog.send(3) });
  await expect(send).toBeInViewport();
  if (screen) await page.setViewportSize(screen);
  await expectAccessible(page);
  await send.click();
  await expect(ask).toBeHidden();
  await expect(page.getByText(REVIEW_TEXT.sentToast(day.provider.name))).toBeVisible();
  await expect(page).not.toHaveURL(new RegExp(`/notes/${day.note.id}`));

  await page.goto(`/notes/${day.note.id}?lane=provider&reason=questions&tab=fix`);
  await expect(page.getByText(REVIEW_TEXT.questions.requestStatus.sent)).toBeVisible();
  for (const group of [REVIEW_TEXT.fix.groups.finding, REVIEW_TEXT.fix.groups.specificity]) {
    await expect(page.getByRole("region", { name: group, exact: true }).getByText(REVIEW_TEXT.fix.asked, { exact: true })).toBeVisible();
  }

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
  await provider.getByRole("button", { name: RESPOND_TEXT.verify }).click();

  const visit = provider.getByRole("region", { name: /^Visit / });
  await expect(visit).toBeVisible();
  const whatToFix = visit.getByRole("region", { name: RESPOND_TEXT.fixes.title });
  const lines = whatToFix.getByRole("list").first().locator(":scope > li");
  await expect(lines).toHaveCount(3);
  await expect(lines.nth(0)).toContainText(GAP_LEAD);
  await expect(lines.nth(1)).toContainText(FINDING_LEAD);
  await expect(lines.nth(1).getByRole("listitem")).toHaveText([FINDING_TITLE]);
  await expect(whatToFix).not.toContainText(FINDING_WORDS);
  await expectAccessible(provider);
  await visit.getByRole("button", { name: new RegExp(`^${RESPOND_TEXT.questions} · `) }).click();
  await visit.getByRole("radio", { name: "Controlled", exact: true }).check({ force: true });
  const finding = visit.getByRole("group", { name: `2. ${FINDING_TITLE}` });
  await finding.getByRole("textbox", { name: RESPOND_TEXT.otherAnswer }).fill("Recheck the A1c and blood pressure at the follow-up visit.");
  const gap = visit.getByRole("group", { name: /^1\. / });
  await gap.getByRole("checkbox", { name: RESPOND_TEXT.notApplicable }).check();
  await expect(gap.getByRole("textbox", { name: new RegExp(`^${RESPOND_TEXT.reason} ?, ${RESPOND_TEXT.optional}$`) })).toBeVisible();
  await expect(visit.getByRole("button", { name: `${RESPOND_TEXT.questions} · ${RESPOND_TEXT.questionsLeft(0)}` })).toBeVisible();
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
