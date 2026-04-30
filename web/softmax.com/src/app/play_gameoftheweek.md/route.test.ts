import { describe, expect, it } from "vitest";

import { GET } from "./route";

describe("/play_gameoftheweek.md", () => {
  it("redirects to the current Game of the Week prompt", () => {
    const response = GET(
      new Request("https://internal.softmax.test/play_gameoftheweek.md"),
    );

    expect(response.status).toBe(307);
    expect(response.headers.get("Location")).toBe(
      "https://softmax.com/play_amongthem.md",
    );
  });
});
