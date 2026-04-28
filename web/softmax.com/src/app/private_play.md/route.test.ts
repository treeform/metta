import { describe, expect, it } from "vitest";

import { GET } from "./route";

describe("/private_play.md", () => {
  it("serves the private AmongThem AI-agent prompt as markdown", async () => {
    const response = GET();

    expect(response.headers.get("Content-Type")).toBe(
      "text/markdown; charset=utf-8",
    );
    expect(response.headers.get("Cache-Control")).toBe("private, no-store");
    const markdown = await response.text();
    expect(markdown).toContain("Use this prompt if you are an AI coding agent");
    expect(markdown).toContain("uv pip install -e .");
    expect(markdown).not.toContain("uv pip install cogames");
    expect(markdown).toContain(
      "cogames tutorial make-policy --amongthem -o amongthem_policy.py",
    );
    expect(markdown).not.toContain("Codex");
    expect(markdown).not.toContain("Metta repo");
    expect(markdown).not.toContain("cogames-agents");
    expect(markdown).toContain(
      "cogames ship \\\n  -p class=amongthem_policy.AmongThemPolicy",
    );
  });
});
