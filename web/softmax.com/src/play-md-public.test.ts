import { readFile } from "node:fs/promises";
import path from "node:path";

import { describe, expect, it } from "vitest";

async function readPlayMd(filename: string): Promise<string> {
  return readFile(path.join(process.cwd(), "public", filename), "utf-8");
}

describe("public play prompts", () => {
  it("serves a Cogs vs Clips prompt from play.md", async () => {
    const markdown = await readPlayMd("play.md");

    expect(markdown).toContain("# Softmax play.md");
    expect(markdown).toContain("cogames");
    expect(markdown).not.toContain("# Softmax play_amongthem.md");
  });

  it("serves an AmongThem prompt from play_amongthem.md", async () => {
    const markdown = await readPlayMd("play_amongthem.md");

    expect(markdown).toContain("# Softmax play_amongthem.md");
    expect(markdown).not.toContain("# Softmax play.md");
    expect(markdown).not.toContain("Alignment League");
  });

  it("keeps a Cogs vs Clips prompt at play_cogsvsclips.md", async () => {
    const markdown = await readPlayMd("play_cogsvsclips.md");

    expect(markdown).toContain("# Softmax play_cogsvsclips.md");
    expect(markdown).toContain("cogames");
    expect(markdown).not.toContain("# Softmax play_amongthem.md");
  });
});
