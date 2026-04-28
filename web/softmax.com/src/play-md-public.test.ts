import { readFile } from "node:fs/promises";
import path from "node:path";

import { describe, expect, it } from "vitest";

describe("public play.md", () => {
  it("keeps the public Alignment League prompt in public assets", async () => {
    const markdown = await readFile(
      path.join(process.cwd(), "public/play.md"),
      "utf-8",
    );

    expect(markdown).toContain("# Softmax play.md");
    expect(markdown).toContain("Alignment League");
    expect(markdown).not.toContain("private Softmax AmongThem leaderboard");
  });
});
