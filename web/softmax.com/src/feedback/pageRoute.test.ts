import { describe, expect, it } from "vitest";

import {
  FEEDBACK_QUERY_PARAM,
  buildFeedbackHref,
  buildFeedbackPageRoute,
  buildFeedbackRelativeUrl,
} from "./pageRoute";

describe("feedback page routes", () => {
  it("normalizes query params and strips feedback state", () => {
    expect(
      buildFeedbackPageRoute(
        "https://softmax.com/observatory/home?z=1&feedback=fb_123&a=2&z=0#ignored",
      ),
    ).toBe("/observatory/home?a=2&z=0&z=1");
  });

  it("adds feedback to a normalized route", () => {
    expect(buildFeedbackHref("/observatory/home?z=1&a=2", "fb_123")).toBe(
      `/observatory/home?a=2&z=1&${FEEDBACK_QUERY_PARAM}=fb_123`,
    );
  });

  it("keeps relative urls shareable without hashes", () => {
    expect(
      buildFeedbackRelativeUrl("/about?feedback=fb_123&tab=team#founders"),
    ).toBe("/about?tab=team");
  });
});
