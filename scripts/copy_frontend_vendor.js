/**
 * Copies reveal.js + highlight.js dist bundles into vendor/ for optional offline use.
 */
const fs = require("fs");
const path = require("path");

const ROOT = path.join(__dirname, "..");
const VENDOR = path.join(ROOT, "vendor");

function mkdir(p) {
  fs.mkdirSync(p, { recursive: true });
}

function copyFile(from, to) {
  mkdir(path.dirname(to));
  fs.copyFileSync(from, to);
}

async function main() {
  mkdir(VENDOR);

  try {
    const revealDist = path.join(ROOT, "node_modules", "reveal.js", "dist");
    const hlDist = path.join(ROOT, "node_modules", "highlight.js");

    copyFile(path.join(revealDist, "reveal.css"), path.join(VENDOR, "reveal.css"));
    copyFile(path.join(revealDist, "reveal.js"), path.join(VENDOR, "reveal.js"));

    copyFile(path.join(hlDist, "styles", "github-dark.min.css"), path.join(VENDOR, "highlight-github-dark.min.css"));
    copyFile(path.join(hlDist, "highlight.min.js"), path.join(VENDOR, "highlight.min.js"));
    console.log("Vendor assets copied to ./vendor/");
  } catch (e) {
    console.warn("Skipping vendor copy (npm optional):", e && e.message ? e.message : e);
  }
}

main();
