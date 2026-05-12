import { describe, expect, it } from "vitest";

import { GET } from "./route";

describe("/observatory/v2/coworld-play/[sessionId]/join", () => {
  it("redirects to the public forwarded origin", async () => {
    const response = await GET(
      new Request(
        "https://localhost:3000/observatory/v2/coworld-play/ps_123/join",
        {
          headers: {
            "x-forwarded-host": "softmax.com",
            "x-forwarded-proto": "https",
          },
        },
      ),
      { params: Promise.resolve({ sessionId: "ps_123" }) },
    );

    expect(response.status).toBe(307);
    expect(response.headers.get("location")).toBe(
      "https://softmax.com/observatory/v2/coworld-play/ps_123/claim",
    );
  });
});
