import { cp, readFile, rm } from "node:fs/promises";

const root = new URL("../", import.meta.url);
const library = new URL("node_modules/pdfjs-dist/", root);
const { version } = JSON.parse(await readFile(new URL("package.json", library), "utf8"));
const target = new URL("public/pdfjs/", root);
const destination = new URL(`${version}/`, target);

const COPIES = [
  ["LICENSE", "LICENSE"],
  ["build/pdf.worker.min.mjs", "pdf.worker.min.mjs"],
  ["wasm/jbig2_nowasm_fallback.js", "wasm/jbig2_nowasm_fallback.js"],
  ["wasm/LICENSE_JBIG2", "wasm/LICENSE_JBIG2"],
  ["wasm/LICENSE_PDFJS_JBIG2", "wasm/LICENSE_PDFJS_JBIG2"],
  ["wasm/openjpeg_nowasm_fallback.js", "wasm/openjpeg_nowasm_fallback.js"],
  ["wasm/LICENSE_OPENJPEG", "wasm/LICENSE_OPENJPEG"],
  ["wasm/LICENSE_PDFJS_OPENJPEG", "wasm/LICENSE_PDFJS_OPENJPEG"],
  ["standard_fonts/", "standard_fonts/"],
  ["cmaps/", "cmaps/"],
];

await rm(target, { recursive: true, force: true });
for (const [from, to] of COPIES) {
  await cp(new URL(from, library), new URL(to, destination), { recursive: true });
}
console.log(`pdf.js ${version} assets copied to public/pdfjs/${version}/`);
