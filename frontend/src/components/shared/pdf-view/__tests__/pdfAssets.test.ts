import { existsSync, readFileSync } from "node:fs";
import { getDocument, GlobalWorkerOptions } from "pdfjs-dist";
import { describe, expect, it, vi } from "vitest";
import { contentSecurityPolicy } from "@/lib/contentSecurityPolicy";
import packageJson from "../../../../../package.json";
import assets from "../../../../../scripts/pdf-assets.json";
import { openPdf, PDF_ASSET_FOLDERS, PDF_WORKER_FILE } from "../pdfjs";

vi.mock("pdfjs-dist", () => ({
  version: "9.8.7",
  GlobalWorkerOptions: { workerSrc: "" },
  VerbosityLevel: { ERRORS: 0 },
  RenderingCancelledException: class extends Error {},
  getDocument: vi.fn(() => ({ promise: Promise.resolve({ numPages: 1, getPage: vi.fn() }), destroy: vi.fn() })),
}));

const FRONTEND = new URL("../../../../../", import.meta.url);
const LIBRARY = new URL("node_modules/pdfjs-dist/", FRONTEND);
const COPIED = assets.copies.map((copy) => copy.to);
const COPY_STEP = "node scripts/pdf-assets.mjs";

function installed(path: string): string {
  return readFileSync(new URL(path, LIBRARY), "utf8");
}

describe("pdf.js files served from this origin", () => {
  it("copy the worker and the folders the viewer points pdf.js at", () => {
    expect(COPIED).toContain(PDF_WORKER_FILE);
    expect(COPIED).toEqual(expect.arrayContaining([PDF_ASSET_FOLDERS.fonts, PDF_ASSET_FOLDERS.cmaps]));
    expect(assets.target).toBe("public/pdfjs/");
  });

  it("copy the JavaScript decoder of every image format the shipped worker loads", () => {
    const worker = installed(`build/${PDF_WORKER_FILE}`);
    const decoders = [...worker.matchAll(/_noWasmFilename\s*=\s*"([^"]+)"/g)].map((found) => `${PDF_ASSET_FOLDERS.decoders}${found[1]}`);

    expect(decoders).toEqual(["wasm/jbig2_nowasm_fallback.js", "wasm/openjpeg_nowasm_fallback.js"]);
    expect(COPIED).toEqual(expect.arrayContaining(decoders));
  });

  it("copy only files the pinned pdf.js release holds", () => {
    const { version } = JSON.parse(installed("package.json")) as { version: string };

    expect(packageJson.dependencies["pdfjs-dist"]).toBe(version);
    expect(assets.copies.filter((copy) => !existsSync(new URL(copy.from, LIBRARY)))).toEqual([]);
  });

  it("are copied before every build and dev server, and the image refuses a build without them", () => {
    const dockerfile = readFileSync(new URL("Dockerfile", FRONTEND), "utf8");

    expect([packageJson.scripts.prebuild, packageJson.scripts.predev]).toEqual([COPY_STEP, COPY_STEP]);
    expect(packageJson.scripts.build).toBe("next build");
    expect(dockerfile).toContain("&& npm run build \\");
    expect(dockerfile).toContain(`require('pdfjs-dist/package.json').version")/${PDF_WORKER_FILE}"`);
    expect(dockerfile.match(/next build/g)).toBeNull();
  });
});

describe("opening a PDF", () => {
  it("keeps WebAssembly off and every file on this origin, so the policy allows neither eval nor WebAssembly", async () => {
    await openPdf(new ArrayBuffer(8));

    expect(GlobalWorkerOptions.workerSrc).toBe("/pdfjs/9.8.7/pdf.worker.min.mjs");
    expect(getDocument).toHaveBeenCalledWith(
      expect.objectContaining({
        useWasm: false,
        wasmUrl: "/pdfjs/9.8.7/wasm/",
        standardFontDataUrl: "/pdfjs/9.8.7/standard_fonts/",
        cMapUrl: "/pdfjs/9.8.7/cmaps/",
        enableXfa: false,
        disableWorkerRendering: true,
      }),
    );
    const policy = contentSecurityPolicy({ nonce: "q1w2e3r4t5y6u7i8o9p0Aa==", development: false });
    expect(policy).toContain("worker-src 'self';");
    expect(policy).not.toContain("wasm-unsafe-eval");
    expect(policy).not.toContain("unsafe-eval");
  });
});
