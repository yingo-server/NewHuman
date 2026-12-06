// Build script. Bundles TypeScript into a single file and copies static assets.
// Output: web-src/dist/{index.html,app.js,styles.css}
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
  sourcemap: false,
  legalComments: "none",
  outfile: join(out, "app.js"),
  logLevel: "info",
});

await copyFile(join(here, "index.html"), join(out, "index.html"));
await copyFile(join(here, "styles.css"), join(out, "styles.css"));

console.log("web build -> dist/");
