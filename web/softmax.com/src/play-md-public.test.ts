import { stat } from "node:fs/promises";
import path from "node:path";

import { describe, expect, it } from "vitest";

const PUBLIC_PLAY_PROMPTS = [
  "league-participate.md",
  "play.md",
  "play_amongthem.md",
  "play_cogsvsclips.md",
];

describe("public play prompts", () => {
  it.each(PUBLIC_PLAY_PROMPTS)("keeps %s available", async (filename) => {
    const file = await stat(path.join(process.cwd(), "public", filename));

    expect(file.isFile()).toBe(true);
    expect(file.size).toBeGreaterThan(0);
  });
});
