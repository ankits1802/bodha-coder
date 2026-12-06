import { cp, readFile, rm } from "node:fs/promises";

const root = new URL("../", import.meta.url);
const library = new URL("node_modules/pdfjs-dist/", root);
const { version } = JSON.parse(await readFile(new URL("package.json", library), "utf8"));
const { target: targetPath, copies } = JSON.parse(await readFile(new URL("pdf-assets.json", import.meta.url), "utf8"));
const target = new URL(targetPath, root);
const destination = new URL(`${version}/`, target);

await rm(target, { recursive: true, force: true });
for (const { from, to } of copies) {
  await cp(new URL(from, library), new URL(to, destination), { recursive: true });
}
console.log(`pdf.js ${version} assets copied to ${targetPath}${version}/`);
