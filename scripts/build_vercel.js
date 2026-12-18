const fs = require("node:fs");
const path = require("node:path");

const projectRoot = path.resolve(__dirname, "..");
const outputDirectory = path.join(projectRoot, "web", "dist");
const publicFiles = [
  ["web/index.html", "index.html"],
  ["web/styles.css", "styles.css"],
  ["web/app.js", "app.js"],
  ["out/t3_asks.csv", "data/t3_asks.csv"],
  ["out/t3_commitments.csv", "data/t3_commitments.csv"],
  ["out/t4_reports.csv", "data/t4_reports.csv"],
  ["out/t4_issues.csv", "data/t4_issues.csv"],
  ["out/dashboard_snapshot.json", "data/dashboard_snapshot.json"],
];

fs.rmSync(outputDirectory, { recursive: true, force: true });

for (const [source, destination] of publicFiles) {
  const sourcePath = path.join(projectRoot, source);
  if (!fs.existsSync(sourcePath)) {
    throw new Error(`Required Vercel input is missing: ${source}`);
  }
  const destinationPath = path.join(outputDirectory, destination);
  fs.mkdirSync(path.dirname(destinationPath), { recursive: true });
  fs.copyFileSync(sourcePath, destinationPath);
}

console.log(`Built static Vercel site at ${outputDirectory}`);
