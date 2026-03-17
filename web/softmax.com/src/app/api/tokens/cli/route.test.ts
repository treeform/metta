import { describe, expect, it } from "vitest";
import { NextRequest } from "next/server";

import { GET } from "./route";

describe("/api/tokens/cli redirect", () => {
  it("redirects old CLI links to /cli-login for backwards compatibility", async () => {
    process.env.NEXTAUTH_URL = "https://softmax.com";

    const request = new NextRequest(
      "https://softmax.com/api/tokens/cli?callback=http%3A%2F%2F127.0.0.1%3A5555%2Fcallback",
    );

    const response = await GET(request);
    const location = response.headers.get("location");
    const redirectUrl = new URL(location ?? "");

    expect(response.status).toBe(307);
    expect(redirectUrl.origin).toBe("https://softmax.com");
    expect(redirectUrl.pathname).toBe("/cli-login");
    expect(redirectUrl.searchParams.get("callback")).toBe(
      "http://localhost:5555/callback",
    );
  });
});
