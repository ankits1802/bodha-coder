import { expect, test, type Locator } from "@playwright/test";
import { SAMPLE_CHECK_TEXT } from "../../src/components/shared/sample-check/strings";
import { REVIEW_TEXT } from "../../src/features/note-review/strings";
import { QUEUE_TEXT } from "../../src/features/queue/strings";
import { TODAY_TEXT } from "../../src/features/today/strings";
import type { GroupRound } from "../../src/lib/api/types";
import { LEVEL_GROUP_LABELS } from "../../src/lib/labels";
import { notePath } from "../../src/lib/paths";
import { expectAccessible } from "../support/accessibility";
import { heading } from "../support/app";
import { seed, type Account } from "../support/seed";
import { signIn } from "../support/signIn";

interface RoundsDay {
  coder: Account;
  notes: { patient: string; id: string }[];
}

const GROUP = "level_correct";
const SAMPLE_PERCENT = 5;
const words = QUEUE_TEXT.round;

type RoundDetail = NonNullable<GroupRound["round"]>;

function groupView(waiting: number, round: RoundDetail | null): GroupRound {
  return { level_group: GROUP, project_id: null, percent: SAMPLE_PERCENT, waiting, round, ended: false };
}

function passedRound(notes: number): RoundDetail {
  return { id: "", status: "approvable", widened: false, notes, next_page: notes, samples: [] };
}

async function markEverySampleRight(panel: Locator): Promise<number> {
  const rows = panel.getByRole("listitem");
  await expect(rows.first()).toBeVisible();
  const count = await rows.count();
  expect(count).toBeGreaterThanOrEqual(5);
  for (let index = 0; index < count; index += 1) {
    const row = rows.nth(index);
    const name = ((await row.getByRole("link").textContent()) ?? "").trim();
    await row.getByRole("button", { name: SAMPLE_CHECK_TEXT.rightFor(name) }).click();
    await expect(row.getByText(SAMPLE_CHECK_TEXT.results.agreed)).toBeVisible();
  }
  return count;
}

test("a coder draws a sample of level-correct notes, marks it right and approves the round together", async ({ page }) => {
  const day = await seed<RoundsDay>("rounds-day");
  const total = day.notes.length;
  await signIn(page, day.coder);
  await expect(heading(page, TODAY_TEXT.title)).toBeVisible();

  const groups = page.getByRole("region", { name: TODAY_TEXT.groupsLabel });
  await groups.getByRole("link", { name: new RegExp(`^${LEVEL_GROUP_LABELS[GROUP]}\\s*,\\s*${total}\\b`) }).click();
  await expect(page).toHaveURL(new RegExp(`/queue\\?group=${GROUP}$`));
  const panel = page.getByRole("region", { name: words.label(LEVEL_GROUP_LABELS[GROUP]) });
  await expect(panel.getByText(words.summary(groupView(total, null)))).toBeVisible();
  const queue = page.getByRole("table", { name: QUEUE_TEXT.tableLabel });
  for (const note of day.notes) await expect(queue).toContainText(note.patient);
  await expectAccessible(page);

  await panel.getByRole("button", { name: words.draw }).click();
  const sampled = await markEverySampleRight(panel);
  expect(sampled).toBeLessThan(total);
  await expect(panel.getByText(words.summary(groupView(0, passedRound(total))))).toBeVisible();
  await expectAccessible(page);

  await panel.getByRole("button", { name: words.approve(total, total) }).click();
  const approved = { approved: day.notes.map((note) => note.id), skipped: [], more: false };
  await expect(panel.getByRole("status").filter({ hasText: words.approved(approved) })).toBeVisible();
  await expect(page.getByText(QUEUE_TEXT.empty)).toBeVisible();
  await expect(queue).toBeHidden();
  await expectAccessible(page);

  const [first] = day.notes;
  await page.goto(notePath(first?.id ?? ""));
  await expect(heading(page, first?.patient ?? "")).toBeVisible();
  await expect(page.getByRole("status").filter({ hasText: REVIEW_TEXT.banner.approved }).first()).toBeVisible();
});
