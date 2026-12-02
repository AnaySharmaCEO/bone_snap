const fs = require("fs");
const { validateBytes } = require("gltf-validator");

async function main() {
  const files = process.argv.slice(2);
  if (files.length === 0) {
    console.error("Usage: node validate.cjs <file1.glb> [...]");
    process.exit(2);
  }
  const results = [];
  let totalErrors = 0;
  for (const filePath of files) {
    const bytes = new Uint8Array(fs.readFileSync(filePath));
    const report = await validateBytes(bytes);
    const numErrors = report.issues?.numErrors ?? 0;
    const numWarnings = report.issues?.numWarnings ?? 0;
    totalErrors += numErrors;
    results.push({
      file: filePath,
      numErrors,
      numWarnings,
      messages: (report.issues?.messages ?? []).slice(0, 25),
    });
  }
  process.stdout.write(JSON.stringify({ totalErrors, results }, null, 2));
  process.exit(totalErrors > 0 ? 1 : 0);
}

main().catch((err) => {
  console.error(err);
  process.exit(2);
});
