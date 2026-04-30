import { readFile } from "node:fs/promises";
import path from "node:path";

import { describe, expect, it } from "vitest";

describe("public play prompts", () => {
  it("serves the Cogs vs Clips starter prompt from play.md", async () => {
    const markdown = await readFile(
      path.join(process.cwd(), "public/play.md"),
      "utf-8",
    );

    expect(markdown).toContain("# Softmax play.md");
    expect(markdown).toContain("Alignment League");
    expect(markdown).toContain("cogames play -m arena -p starter");
    expect(markdown).not.toContain("AmongThem Game of the Week");
  });

  it("serves the AmongThem Game of the Week prompt from play_amongthem.md", async () => {
    const markdown = await readFile(
      path.join(process.cwd(), "public/play_amongthem.md"),
      "utf-8",
    );

    expect(markdown).toContain("# Softmax play_amongthem.md");
    expect(markdown).toContain("AmongThem Game of the Week");
    expect(markdown).toContain("export SEASON=among-them");
    expect(markdown).toContain('--season "$SEASON"');
    expect(markdown).not.toContain("Alignment League");
  });

  it("keeps the Cogs vs Clips starter prompt at play_cogsvsclips.md", async () => {
    const markdown = await readFile(
      path.join(process.cwd(), "public/play_cogsvsclips.md"),
      "utf-8",
    );

    expect(markdown).toContain("# Softmax play_cogsvsclips.md");
    expect(markdown).toContain("Alignment League");
    expect(markdown).not.toContain("private Softmax AmongThem leaderboard");
  });
});
