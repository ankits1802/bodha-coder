import { AUDIT_TEXT } from "../../src/features/audit/strings";
import { REVIEW_TEXT } from "../../src/features/note-review/strings";
import { auditPath, notePath, PROJECT_PARAM, projectQueuePath, VISIT_LEVELS_PATH } from "../../src/lib/paths";
import { expectAccessible } from "../support/accessibility";
import { SITE_ORIGIN } from "../support/app";
import { startingWith } from "./dialogs";
import { expect, test } from "./fixtures";
import { keepShot } from "./shots";
import { expectPrimaryByKeyboard, open, settle, sweep } from "./visit";
import { sweepWorld } from "./world";

test("admin on the bulk audit project with notes", async ({ page, signIn }) => {
  const { project } = await sweepWorld();
  await signIn("admin");
  await open(page, SITE_ORIGIN, {
    path: auditPath(project.id),
    ready: (shown) => shown.getByRole("heading", { level: 1, name: project.name }),
  });
  await expectAccessible(page);
  await expectPrimaryByKeyboard(page);
  const details = page.getByRole("button", { name: startingWith(AUDIT_TEXT.notes.detailsFor(project.note.patient, "")) });
  await details.click();
  await expect(details).toHaveAttribute("aria-expanded", "true");
  await settle(page, details);
  await expectAccessible(page);
  await keepShot(page);
});

test("coder on the bulk audit project's review queue", async ({ page, signIn }) => {
  const { project } = await sweepWorld();
  await signIn("coder");
  await sweep(page, SITE_ORIGIN, { path: projectQueuePath(project.id) });
});

test("coder reviews the bulk audit project's billed-higher note", async ({ page, signIn }) => {
  const { project } = await sweepWorld();
  await signIn("coder");
  await sweep(page, SITE_ORIGIN, {
    path: `${notePath(project.note.id)}?${new URLSearchParams({ [PROJECT_PARAM]: project.id }).toString()}`,
    ready: (shown) => shown.getByRole("button", { name: startingWith(REVIEW_TEXT.actions.confirmAuditPlain) }).first(),
  });
});

test("admin on visit levels of the seeded quarter", async ({ page, signIn }) => {
  const world = await sweepWorld();
  await signIn("admin");
  await sweep(page, SITE_ORIGIN, { path: `${VISIT_LEVELS_PATH}?${new URLSearchParams({ value: world.visit_levels.quarter }).toString()}` });
});

test("admin on visit levels of the seeded month", async ({ page, signIn }) => {
  const world = await sweepWorld();
  await signIn("admin");
  const query = new URLSearchParams({ period: "month", value: world.visit_levels.month });
  await sweep(page, SITE_ORIGIN, { path: `${VISIT_LEVELS_PATH}?${query.toString()}` });
});
