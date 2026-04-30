import { describe, expect, it } from "vitest";

import {
  canDeleteFeedbackMark,
  canDeleteFeedbackSession,
  canManageFeedbackSession,
  canMutateFeedbackMark,
} from "./permissions";

describe("feedback permissions", () => {
  it("lets any authenticated team viewer manage session metadata", () => {
    expect(
      canManageFeedbackSession({ createdById: "u_creator" }, "u_creator"),
    ).toBe(true);
    expect(
      canManageFeedbackSession({ createdById: "u_creator" }, "u_other"),
    ).toBe(true);
  });

  it("only lets the session creator delete the session", () => {
    expect(
      canDeleteFeedbackSession({ createdById: "u_creator" }, "u_creator"),
    ).toBe(true);
    expect(
      canDeleteFeedbackSession({ createdById: "u_creator" }, "u_other"),
    ).toBe(false);
  });

  it("only lets the mark author mutate a mark", () => {
    expect(canMutateFeedbackMark({ authorId: "u_author" }, "u_author")).toBe(
      true,
    );
    expect(canMutateFeedbackMark({ authorId: "u_author" }, "u_other")).toBe(
      false,
    );
  });

  it("lets either the mark author or the session creator delete a mark", () => {
    const mark = {
      authorId: "u_author",
      session: { createdById: "u_creator" },
    };

    expect(canDeleteFeedbackMark(mark, "u_author")).toBe(true);
    expect(canDeleteFeedbackMark(mark, "u_creator")).toBe(true);
    expect(canDeleteFeedbackMark(mark, "u_other")).toBe(false);
  });
});
