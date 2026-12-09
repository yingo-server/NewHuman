// Bundle TS to a single file; copy the single stylesheet.
import { build } from "esbuild";
import { copyFile, mkdir, rm } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const out = join(here, "dist");
await rm(out, { recursive: true, force: true });
await mkdir(out, { recursive: true });

await build({
  entryPoints: [join(here, "src", "main.ts")],
  bundle: true,
  format: "esm",
  target: ["es2022"],
  minify: true,
  outfile: join(out, "app.js"),
  logLevel: "info",
});

await build({
  entryPoints: [join(here, "styles", "index.css")],
  bundle: true,
  minify: true,
  outfile: join(out, "styles.css"),
  logLevel: "info",
});
await copyFile(join(here, "index.html"), join(out, "index.html"));
console.log("web build -> dist/");
