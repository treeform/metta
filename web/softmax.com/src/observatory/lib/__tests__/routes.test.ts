import { describe, expect, it } from "vitest";

import { credentialsRoute, observatoryV2Route, profileRoute } from "../routes";

describe("credentialsRoute", () => {
  it("builds the credentials route", () => {
    expect(credentialsRoute()).toBe("/observatory/credentials");
  });
});

describe("profileRoute", () => {
  it("builds the base profile route", () => {
    expect(profileRoute()).toBe("/observatory/profile");
  });

  it("includes query params for policy version and tab", () => {
    expect(
      profileRoute({
        policyVersionId: " e357a20e-ac07-44d9-a9b6-d07b6fc1f533 ",
        tab: "coordination",
      }),
    ).toBe(
      "/observatory/profile?policyVersionId=e357a20e-ac07-44d9-a9b6-d07b6fc1f533&tab=coordination",
    );
  });

  it("drops empty query params", () => {
    expect(
      profileRoute({
        policyVersionId: " ",
        tab: "",
      }),
    ).toBe("/observatory/profile");
  });
});

describe("observatoryV2Route", () => {
  it("builds the v2 route", () => {
    expect(observatoryV2Route()).toBe("/observatory/v2");
  });
});
