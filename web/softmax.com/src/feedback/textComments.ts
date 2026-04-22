"use client";

import type { FeedbackTextCommentRecord } from "./types";
import { buildFeedbackSelector, resolveFeedbackElement } from "./dom";

const FEEDBACK_TEXT_COMMENT_CONTEXT_LENGTH = 32;

type FeedbackTextNodeSpan = {
  node: Text;
  startOffset: number;
  endOffset: number;
};

export type FeedbackTextCommentDraft = {
  pageRoute: string;
  pageUrl: string;
  anchorSelector: string;
  selectedText: string;
  quotePrefix: string;
  quoteSuffix: string;
  startOffset: number;
  endOffset: number;
  rectX: number;
  rectY: number;
  rectWidth: number;
  rectHeight: number;
  viewportWidth: number;
  viewportHeight: number;
};

export type FeedbackTextCommentDraftResult =
  | { kind: "success"; draft: FeedbackTextCommentDraft }
  | { kind: "across-blocks" }
  | { kind: "ignored" };

export type FeedbackTextCommentMatchInput = Pick<
  FeedbackTextCommentRecord,
  "selectedText" | "quotePrefix" | "quoteSuffix" | "startOffset" | "endOffset"
> & {
  fullText: string;
};

export type FeedbackTextCommentResolved = {
  foundRange: boolean;
  left: number;
  top: number;
  sortLeft: number;
  sortTop: number;
  rects: Array<{
    left: number;
    top: number;
    width: number;
    height: number;
  }>;
  selectedText: string;
  visible: boolean;
};

function clamp(value: number, min: number, max: number): number {
  return Math.min(Math.max(value, min), max);
}

function isViewportRectVisible(rect: {
  height: number;
  left: number;
  top: number;
  width: number;
}) {
  if (typeof window === "undefined") {
    return true;
  }

  return (
    rect.left + rect.width >= 0 &&
    rect.left <= window.innerWidth &&
    rect.top + rect.height >= 0 &&
    rect.top <= window.innerHeight
  );
}

function isFeedbackTextCommentEditableContainer(element: HTMLElement): boolean {
  return (
    element instanceof HTMLInputElement ||
    element instanceof HTMLTextAreaElement ||
    element instanceof HTMLSelectElement ||
    element.isContentEditable
  );
}

function resolveSelectionElement(node: Node): HTMLElement | null {
  if (node instanceof HTMLElement) {
    return node;
  }

  return node.parentElement;
}

function isBlockAnchorElement(element: HTMLElement): boolean {
  if (element === document.body || element === document.documentElement) {
    return false;
  }

  const display = window.getComputedStyle(element).display;
  return (
    display !== "inline" &&
    display !== "contents" &&
    !display.startsWith("inline")
  );
}

function findNearestBlockAnchor(
  element: HTMLElement | null,
): HTMLElement | null {
  let current = element;

  while (current) {
    if (isFeedbackTextCommentEditableContainer(current)) {
      return null;
    }

    if (isBlockAnchorElement(current)) {
      return current;
    }

    current = current.parentElement;
  }

  return null;
}

function buildViewportRect(rect: DOMRect | DOMRectReadOnly) {
  return {
    rectX: Math.round(rect.left),
    rectY: Math.round(rect.top),
    rectWidth: Math.round(rect.width),
    rectHeight: Math.round(rect.height),
    viewportWidth: Math.round(window.innerWidth),
    viewportHeight: Math.round(window.innerHeight),
  };
}

function buildFeedbackTextNodeSpans(root: HTMLElement): FeedbackTextNodeSpan[] {
  const spans: FeedbackTextNodeSpan[] = [];
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  let offset = 0;
  let currentNode = walker.nextNode();

  while (currentNode) {
    if (currentNode instanceof Text) {
      const length = currentNode.nodeValue?.length ?? 0;
      spans.push({
        node: currentNode,
        startOffset: offset,
        endOffset: offset + length,
      });
      offset += length;
    }

    currentNode = walker.nextNode();
  }

  return spans;
}

function buildTextCommentContext(
  fullText: string,
  startOffset: number,
  endOffset: number,
) {
  return {
    quotePrefix: fullText.slice(
      Math.max(0, startOffset - FEEDBACK_TEXT_COMMENT_CONTEXT_LENGTH),
      startOffset,
    ),
    quoteSuffix: fullText.slice(
      endOffset,
      Math.min(
        fullText.length,
        endOffset + FEEDBACK_TEXT_COMMENT_CONTEXT_LENGTH,
      ),
    ),
  };
}

function buildRangeOffsetFromRoot(
  range: Range,
  root: HTMLElement,
  edge: "start" | "end",
) {
  const offsetRange = document.createRange();
  offsetRange.selectNodeContents(root);
  if (edge === "start") {
    offsetRange.setEnd(range.startContainer, range.startOffset);
  } else {
    offsetRange.setEnd(range.endContainer, range.endOffset);
  }

  return offsetRange.toString().length;
}

function buildRangeFromOffsets(
  root: HTMLElement,
  startOffset: number,
  endOffset: number,
): Range | null {
  const spans = buildFeedbackTextNodeSpans(root);
  const startSpan = spans.find(
    (span) => startOffset >= span.startOffset && startOffset <= span.endOffset,
  );
  const endSpan = spans.find(
    (span) => endOffset >= span.startOffset && endOffset <= span.endOffset,
  );

  if (!startSpan || !endSpan) {
    return null;
  }

  const range = document.createRange();
  range.setStart(startSpan.node, startOffset - startSpan.startOffset);
  range.setEnd(endSpan.node, endOffset - endSpan.startOffset);
  return range;
}

function countSharedPrefix(actual: string, expected: string): number {
  let index = 0;
  while (
    index < actual.length &&
    index < expected.length &&
    actual[index] === expected[index]
  ) {
    index += 1;
  }

  return index;
}

function countSharedSuffix(actual: string, expected: string): number {
  let index = 0;
  while (
    index < actual.length &&
    index < expected.length &&
    actual[actual.length - 1 - index] === expected[expected.length - 1 - index]
  ) {
    index += 1;
  }

  return index;
}

export function findBestFeedbackTextCommentMatch({
  endOffset,
  fullText,
  quotePrefix,
  quoteSuffix,
  selectedText,
  startOffset,
}: FeedbackTextCommentMatchInput): {
  endOffset: number;
  startOffset: number;
} | null {
  if (!selectedText || fullText.length === 0) {
    return null;
  }

  if (
    fullText.slice(startOffset, endOffset) === selectedText &&
    fullText
      .slice(Math.max(0, startOffset - quotePrefix.length), startOffset)
      .endsWith(quotePrefix) &&
    fullText
      .slice(endOffset, endOffset + quoteSuffix.length)
      .startsWith(quoteSuffix)
  ) {
    return { startOffset, endOffset };
  }

  let bestMatch: {
    endOffset: number;
    score: number;
    startOffset: number;
  } | null = null;
  let searchOffset = 0;

  while (searchOffset <= fullText.length) {
    const nextIndex = fullText.indexOf(selectedText, searchOffset);
    if (nextIndex === -1) {
      break;
    }

    const candidateStart = nextIndex;
    const candidateEnd = nextIndex + selectedText.length;
    const candidatePrefix = fullText.slice(
      Math.max(0, candidateStart - quotePrefix.length),
      candidateStart,
    );
    const candidateSuffix = fullText.slice(
      candidateEnd,
      candidateEnd + quoteSuffix.length,
    );
    const score =
      countSharedSuffix(candidatePrefix, quotePrefix) * 5 +
      countSharedPrefix(candidateSuffix, quoteSuffix) * 5 -
      Math.abs(candidateStart - startOffset);

    if (!bestMatch || score > bestMatch.score) {
      bestMatch = {
        startOffset: candidateStart,
        endOffset: candidateEnd,
        score,
      };
    }

    searchOffset = nextIndex + 1;
  }

  if (!bestMatch) {
    return null;
  }

  return {
    startOffset: bestMatch.startOffset,
    endOffset: bestMatch.endOffset,
  };
}

export function buildFeedbackTextCommentDraft(
  pageRoute: string,
  selection: Selection,
  widgetRoot: HTMLElement | null,
): FeedbackTextCommentDraftResult {
  if (selection.rangeCount !== 1 || selection.isCollapsed) {
    return { kind: "ignored" };
  }

  const range = selection.getRangeAt(0);
  if (range.toString().trim().length === 0) {
    return { kind: "ignored" };
  }

  const startElement = resolveSelectionElement(range.startContainer);
  const endElement = resolveSelectionElement(range.endContainer);
  if (!startElement || !endElement) {
    return { kind: "ignored" };
  }

  if (
    widgetRoot?.contains(startElement) ||
    widgetRoot?.contains(endElement) ||
    isFeedbackTextCommentEditableContainer(startElement) ||
    isFeedbackTextCommentEditableContainer(endElement)
  ) {
    return { kind: "ignored" };
  }

  const startAnchor = findNearestBlockAnchor(startElement);
  const endAnchor = findNearestBlockAnchor(endElement);
  if (!startAnchor || startAnchor !== endAnchor) {
    return { kind: "across-blocks" };
  }

  const startOffset = buildRangeOffsetFromRoot(range, startAnchor, "start");
  const endOffset = buildRangeOffsetFromRoot(range, startAnchor, "end");
  if (endOffset <= startOffset) {
    return { kind: "ignored" };
  }

  const fullText = startAnchor.textContent ?? "";
  const selectedText = fullText.slice(startOffset, endOffset);
  if (selectedText.trim().length === 0) {
    return { kind: "ignored" };
  }

  const rect = range.getClientRects()[0] ?? range.getBoundingClientRect();
  const context = buildTextCommentContext(fullText, startOffset, endOffset);

  return {
    kind: "success",
    draft: {
      pageRoute,
      pageUrl: window.location.href,
      anchorSelector: buildFeedbackSelector(startAnchor),
      selectedText,
      quotePrefix: context.quotePrefix,
      quoteSuffix: context.quoteSuffix,
      startOffset,
      endOffset,
      ...buildViewportRect(rect),
    },
  };
}

function buildFallbackTextCommentPosition(
  textComment: Pick<
    FeedbackTextCommentRecord | FeedbackTextCommentDraft,
    | "rectHeight"
    | "rectWidth"
    | "rectX"
    | "rectY"
    | "viewportHeight"
    | "viewportWidth"
    | "selectedText"
  >,
): FeedbackTextCommentResolved {
  if (typeof window === "undefined") {
    return {
      foundRange: false,
      left: 8,
      sortLeft: 0,
      sortTop: 0,
      top: 8,
      rects: [],
      selectedText: textComment.selectedText,
      visible: true,
    };
  }

  const left =
    textComment.viewportWidth > 0
      ? Math.round(
          (textComment.rectX / textComment.viewportWidth) * window.innerWidth,
        )
      : textComment.rectX;
  const top =
    textComment.viewportHeight > 0
      ? Math.round(
          (textComment.rectY / textComment.viewportHeight) * window.innerHeight,
        )
      : textComment.rectY;
  const width =
    textComment.viewportWidth > 0
      ? Math.round(
          (textComment.rectWidth / textComment.viewportWidth) *
            window.innerWidth,
        )
      : textComment.rectWidth;

  return {
    foundRange: false,
    left: Math.round(left + width + 8),
    sortLeft: Math.round(left + window.scrollX),
    sortTop: Math.round(top + window.scrollY),
    top: Math.round(top - 8),
    rects: [],
    selectedText: textComment.selectedText,
    visible: isViewportRectVisible({
      left,
      top,
      width,
      height: Math.max(textComment.rectHeight, 12),
    }),
  };
}

export function resolveFeedbackTextComment(
  textComment: FeedbackTextCommentRecord | FeedbackTextCommentDraft,
): FeedbackTextCommentResolved {
  if (typeof window === "undefined") {
    return buildFallbackTextCommentPosition(textComment);
  }

  const anchor = resolveFeedbackElement(textComment.anchorSelector);
  if (!anchor) {
    return buildFallbackTextCommentPosition(textComment);
  }

  const fullText = anchor.textContent ?? "";
  const match = findBestFeedbackTextCommentMatch({
    fullText,
    selectedText: textComment.selectedText,
    quotePrefix: textComment.quotePrefix,
    quoteSuffix: textComment.quoteSuffix,
    startOffset: textComment.startOffset,
    endOffset: textComment.endOffset,
  });
  if (!match) {
    return buildFallbackTextCommentPosition(textComment);
  }

  const range = buildRangeFromOffsets(
    anchor,
    match.startOffset,
    match.endOffset,
  );
  if (!range) {
    return buildFallbackTextCommentPosition(textComment);
  }

  const rects = Array.from(range.getClientRects()).map((rect) => ({
    left: Math.round(rect.left),
    top: Math.round(rect.top),
    width: Math.round(rect.width),
    height: Math.round(rect.height),
  }));
  const firstRect = rects[0];
  if (!firstRect) {
    return buildFallbackTextCommentPosition(textComment);
  }

  return {
    foundRange: true,
    left: Math.round(firstRect.left + firstRect.width + 8),
    sortLeft: Math.round(firstRect.left + window.scrollX),
    sortTop: Math.round(firstRect.top + window.scrollY),
    top: Math.round(firstRect.top - 8),
    rects,
    selectedText: range.toString(),
    visible: rects.some((rect) => isViewportRectVisible(rect)),
  };
}
