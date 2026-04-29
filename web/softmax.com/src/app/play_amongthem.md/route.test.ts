import { describe, expect, it } from "vitest";

import { GET } from "./route";

describe("/play_amongthem.md", () => {
  it("redirects to the canonical public play.md prompt", () => {
    const response = GET(new Request("https://softmax.com/play_amongthem.md"));

    expect(response.status).toBe(307);
    expect(response.headers.get("Location")).toBe(
      "https://softmax.com/play.md",
    );
  });
});
