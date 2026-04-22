// @vitest-environment jsdom

import { describe, expect, it } from "vitest";

import { getFeedbackTargetText, isFeedbackTextEditable } from "./dom";

describe("feedback diff-marked elements", () => {
  it("reads the stored after text instead of diff markup text content", () => {
    const element = document.createElement("p");
    element.dataset.feedbackTextEditAfter = "new text";
    element.innerHTML =
      '<span data-feedback-text-edit-deleted="true">old</span> <span data-feedback-text-edit-added="true">new</span> text';

    expect(getFeedbackTargetText(element)).toBe("new text");
  });

  it("keeps inline diff elements editable", () => {
    const element = document.createElement("p");
    element.dataset.feedbackTextEditAfter = "new text";
    element.innerHTML =
      '<span data-feedback-text-edit-deleted="true">old</span> <span data-feedback-text-edit-added="true">new</span> text';

    expect(isFeedbackTextEditable(element)).toBe(true);
  });
});
