import { test, type Page, type ViewportSize } from "@playwright/test";

const SHOTS_PROJECT = "sweep";
const DARK_PROJECT = "sweep-dark";
const DARK_PREFIX = "dark-";
const UNSAFE = /[^a-z0-9]+/g;
const TALLEST_SHOT = 16_000;
const GROWTH_PASSES = 3;
const DARK_SHOTS: ReadonlySet<string> = new Set([
  "admin-on-today-with-data",
  "coder-on-queue-with-data",
  "coder-reviews-the-coder-note",
  "coder-reviews-the-coder-note-on-the-cdi-tab",
  "cdi-reviews-the-provider-note-on-the-to-fix-tab",
  "admin-on-insights-with-data",
  "admin-on-the-bulk-audit-project-with-notes",
  "admin-on-help-with-every-topic-open",
  "public",
  "public-pricing",
  "hq-on-hq",
  "admin-on-settings-plan-with-data",
]);

function slug(text: string): string {
  return text.toLowerCase().replace(UNSAFE, "-").replace(/^-|-$/g, "");
}

function shotName(title: string, project: string, suffix?: string): string | null {
  const base = slug(title);
  const name = suffix ? `${base}-${slug(suffix)}` : base;
  if (project === SHOTS_PROJECT) return name;
  return project === DARK_PROJECT && DARK_SHOTS.has(base) ? `${DARK_PREFIX}${name}` : null;
}

function hiddenPaneHeight(page: Page): Promise<number> {
  return page.evaluate(() => {
    const scrolled = [...document.querySelectorAll("body *:not(textarea)")].filter((element) => {
      const overflow = getComputedStyle(element).overflowY;
      return (overflow === "auto" || overflow === "scroll") && element.scrollHeight > element.clientHeight + 1;
    });
    return Math.max(0, ...scrolled.map((element) => element.scrollHeight - element.clientHeight));
  });
}

async function resize(page: Page, width: number, height: number): Promise<void> {
  await page.setViewportSize({ width, height });
  await page.evaluate(() => new Promise<void>((done) => requestAnimationFrame(() => requestAnimationFrame(() => done()))));
}

async function fitPanes(page: Page, size: ViewportSize): Promise<void> {
  let height = size.height;
  let hidden = await hiddenPaneHeight(page);
  for (let pass = 0; pass < GROWTH_PASSES && hidden > 0 && height < TALLEST_SHOT; pass += 1) {
    const grown = Math.min(TALLEST_SHOT, height + hidden);
    await resize(page, size.width, grown);
    const left = await hiddenPaneHeight(page);
    if (left >= hidden) return resize(page, size.width, height);
    height = grown;
    hidden = left;
  }
}

export async function keepShot(page: Page, suffix?: string): Promise<void> {
  const folder = process.env.SWEEP_SHOTS_DIR;
  const info = test.info();
  const name = shotName(info.title, info.project.name, suffix);
  const size = page.viewportSize();
  if (!folder || !name) return;
  if (size) await fitPanes(page, size);
  await page.screenshot({ path: `${folder}/${name}.png`, fullPage: true });
  if (size) await page.setViewportSize(size);
}
