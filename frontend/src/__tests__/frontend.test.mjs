import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";

test("frontend never references GROQ_API_KEY or YOUTUBE_API_KEY", () => {
  const srcDir = path.resolve(process.cwd(), "src");
  const files = [];
  function walk(dir) {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) walk(full);
      else if (/\.(ts|tsx|js|mjs)$/.test(entry.name)) files.push(full);
    }
  }
  walk(srcDir);

  for (const file of files) {
    if (file.endsWith("frontend.test.mjs")) continue;
    const content = fs.readFileSync(file, "utf8");
    assert.equal(
      content.includes("GROQ_API_KEY"),
      false,
      `Secret key leaked in ${file}`
    );
    assert.equal(
      content.includes("YOUTUBE_API_KEY"),
      false,
      `Secret key leaked in ${file}`
    );
  }
});

test("frontend uses NEXT_PUBLIC_API_BASE_URL in api client", () => {
  const apiFile = fs.readFileSync(
    path.resolve(process.cwd(), "src/lib/api.ts"),
    "utf8"
  );
  assert.equal(apiFile.includes("NEXT_PUBLIC_API_BASE_URL"), true);
});
