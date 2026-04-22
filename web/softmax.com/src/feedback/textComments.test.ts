// @vitest-environment jsdom

import { beforeEach, describe, expect, it } from "vitest";

import {
  buildFeedbackTextCommentDraft,
  findBestFeedbackTextCommentMatch,
} from "./textComments";

describe("findBestFeedbackTextCommentMatch", () => {
  it("keeps an exact offset match when the quote context still matches", () => {
    expect(
      findBestFeedbackTextCommentMatch({
        fullText: "alpha beta gamma",
        selectedText: "beta",
        quotePrefix: "alpha ",
        quoteSuffix: " gamma",
        startOffset: 6,
        endOffset: 10,
      }),
    ).toEqual({
      startOffset: 6,
      endOffset: 10,
    });
  });

  it("re-anchors to the only remaining match when text moves within the block", () => {
    expect(
      findBestFeedbackTextCommentMatch({
        fullText: "alpha intro beta gamma delta",
        selectedText: "beta",
        quotePrefix: "alpha ",
        quoteSuffix: " gamma",
        startOffset: 6,
        endOffset: 10,
      }),
    ).toEqual({
      startOffset: 12,
      endOffset: 16,
    });
  });

  it("returns null when the selected text is gone", () => {
    expect(
      findBestFeedbackTextCommentMatch({
        fullText: "alpha gamma delta",
        selectedText: "beta",
        quotePrefix: "alpha ",
        quoteSuffix: " gamma",
        startOffset: 6,
        endOffset: 10,
      }),
    ).toBeNull();
  });
});

describe("buildFeedbackTextCommentDraft", () => {
  beforeEach(() => {
    document.body.innerHTML = "";
    window.getSelection()?.removeAllRanges();
  });

  it("returns across-blocks when the selection spans multiple blocks", () => {
    document.body.innerHTML = `
      <p id="first">Alpha block</p>
      <p id="second">Beta block</p>
    `;

    const firstText = document.querySelector("#first")?.firstChild;
    const secondText = document.querySelector("#second")?.firstChild;
    expect(firstText).toBeInstanceOf(Text);
    expect(secondText).toBeInstanceOf(Text);

    const range = document.createRange();
    range.setStart(firstText as Text, 0);
    range.setEnd(secondText as Text, 4);

    const selection = window.getSelection();
    expect(selection).not.toBeNull();
    selection?.removeAllRanges();
    selection?.addRange(range);

    expect(buildFeedbackTextCommentDraft("/docs", selection!, null)).toEqual({
      kind: "across-blocks",
    });
  });
});
