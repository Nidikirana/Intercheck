import fs from "node:fs";
import path from "node:path";

const SRC_DIR = path.resolve(process.cwd(), "src");
const COPY_FILE = path.normalize(path.join(SRC_DIR, "content", "copy.ts"));

const BANNED_NON_COPY_PATTERNS = [
  { name: "safe", regex: /\bsafe\b/i },
  { name: "dangerous", regex: /\bdangerous\b/i },
  { name: "bad", regex: /\bbad\b/i },
  { name: "avoid", regex: /\bavoid\b/i },
  { name: "should not", regex: /\bshould not\b/i },
  { name: "take with", regex: /\btake with\b/i },
  { name: "hours apart", regex: /\bhours apart\b/i },
  { name: "dose", regex: /\bdose\b/i },
  { name: "alternative", regex: /\balternative\b/i },
];

const BANNED_COPY_PATTERNS = [
  { name: "safe", regex: /\bsafe\b/i },
  { name: "dangerous", regex: /\bdangerous\b/i },
  { name: "bad", regex: /\bbad\b/i },
  { name: "should not", regex: /\bshould not\b/i },
  { name: "take with", regex: /\btake with\b/i },
  { name: "hours apart", regex: /\bhours apart\b/i },
  { name: "alternative", regex: /\balternative\b/i },
];

function walk(dir) {
  const out = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      out.push(...walk(full));
    } else {
      out.push(full);
    }
  }
  return out;
}

const failures = [];

for (const filePath of walk(SRC_DIR)) {
  const normPath = path.normalize(filePath);
  const content = fs.readFileSync(normPath, "utf8");
  const lines = content.split(/\r?\n/);

  if (normPath === COPY_FILE) {
    lines.forEach((line, idx) => {
      for (const pat of BANNED_COPY_PATTERNS) {
        if (pat.regex.test(line)) {
          failures.push(`copy.ts:${idx + 1}: forbidden "${pat.name}" -> ${line.trim()}`);
        }
      }
      if (/\bavoid\b/i.test(line)) {
        failures.push(`copy.ts:${idx + 1}: bare "avoid" not allowed -> ${line.trim()}`);
      }
      const avoidedMatches = line.match(/\b\w*avoid\w*\b/gi) || [];
      for (const m of avoidedMatches) {
        if (m.toLowerCase() !== "avoided" || !/strictly avoided/i.test(line)) {
          failures.push(
            `copy.ts:${idx + 1}: "avoid*" only allowed as "strictly avoided" inside Major text -> ${line.trim()}`
          );
        }
      }
    });
    continue;
  }

  lines.forEach((line, idx) => {
    // Allow standard CSS print rule `break-inside: avoid;` / `page-break-inside: avoid;` in CSS files only.
    const sanitizedLine =
      normPath.endsWith(".css")
        ? line.replace(/\b(?:page-)?break-inside:\s*avoid\s*;/gi, "")
        : line;

    for (const pat of BANNED_NON_COPY_PATTERNS) {
      if (pat.regex.test(sanitizedLine)) {
        failures.push(
          `${path.relative(process.cwd(), normPath)}:${idx + 1}: forbidden "${pat.name}" -> ${line.trim()}`
        );
      }
    }
  });
}

if (failures.length > 0) {
  console.error("Content guardrail failed:");
  for (const f of failures) {
    console.error("  " + f);
  }
  process.exit(1);
}

console.log("check:content passed with 0 violations across frontend/src.");
