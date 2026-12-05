import fs from "node:fs";
import path from "node:path";

if (process.env.ALLOW_PLACEHOLDERS === "1") {
  console.log("Release gate skipped (ALLOW_PLACEHOLDERS=1 preview build).");
  process.exit(0);
}

const distDir = path.resolve(import.meta.dirname, "..", "dist");
if (!fs.existsSync(distDir)) {
  console.error(`Release gate failed: dist directory missing at ${distDir}`);
  process.exit(1);
}

const forbiddenPatterns = [
  { label: "unresolved placeholder marker", pattern: "[PLACEHOLDER" },
  { label: "debug query route", pattern: "ui=debug" },
  { label: "Debug view label", pattern: "Debug view" },
  { label: "Debug UI label", pattern: "Debug UI" },
  { label: "Pure-CS phrase", pattern: "Pure-CS" },
];

const checkExts = new Set([".html", ".js", ".css"]);
const findings = [];

function walk(dir) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      walk(full);
    } else if (checkExts.has(path.extname(entry.name))) {
      const content = fs.readFileSync(full, "utf8");
      for (const { label, pattern } of forbiddenPatterns) {
        if (content.includes(pattern)) {
          findings.push(`${path.relative(distDir, full)} matched ${label} (${JSON.stringify(pattern)})`);
        }
      }
    }
  }
}

walk(distDir);

if (findings.length > 0) {
  console.error("Production release gate FAILED:");
  for (const line of findings) {
    console.error(`  - ${line}`);
  }
  process.exit(1);
}

console.log("Production release gate passed: 0 placeholders, 0 debug markers, 0 legacy strings.");
