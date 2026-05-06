import { describe, expect, it } from "vitest";

import { buildEmbeddedProfileUrl } from "../profile";

describe("buildEmbeddedProfileUrl", () => {
  it("adds the typed profile params to the embedded profile URL", () => {
    expect(
      buildEmbeddedProfileUrl("https://profile.example/surface", {
        policyVersionId: "policy-version-1",
        tab: "pantheon",
      }),
    ).toBe(
      "https://profile.example/surface?policyVersionId=policy-version-1&tab=pantheon",
    );
  });

  it("leaves optional params out when the caller has none", () => {
    expect(buildEmbeddedProfileUrl("https://profile.example/surface")).toBe(
      "https://profile.example/surface",
    );
  });
});
