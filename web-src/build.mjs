// Bundle TS to a single file; concatenate the three CSS layers in order.
import { build } from "esbuild";
import { copyFile, mkdir, readFile, rm, writeFile } from "node:fs/promises";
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

const layers = ["tokens.css", "base.css", "ui.css"];
const css = await Promise.all(layers.map((f) => readFile(join(here, "src", "styles", f), "utf8")));
await writeFile(join(out, "styles.css"), css.join("\n\n"));
await copyFile(join(here, "index.html"), join(out, "index.html"));
console.log("web build -> dist/");
