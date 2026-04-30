"use client";

import { type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { formatDistanceToNow } from "date-fns";

import {
  createFeedbackComment,
  createFeedbackTextComment,
  createFeedbackTextEdit,
  deleteFeedbackComment,
  deleteFeedbackTextComment,
  deleteFeedbackTextEdit,
  fetchFeedbackPage,
  fetchFeedbackSessionExport,
  forkFeedbackSession,
  patchFeedbackSession,
  updateFeedbackComment,
  updateFeedbackTextEdit,
  updateFeedbackTextComment,
} from "./clientApi";
import {
  buildFeedbackTargetDraft,
  findFeedbackTargetElement,
  getFeedbackTargetText,
  isFeedbackTextEditable,
  resolveFeedbackElement,
  type FeedbackTargetDraft,
} from "./dom";
import { buildFeedbackHref } from "./pageRoute";
import {
  buildFeedbackTextCommentDraft,
  resolveFeedbackTextComment,
  type FeedbackTextCommentDraft,
} from "./textComments";
import type {
  FeedbackCommentRecord,
  FeedbackPageData,
  FeedbackSessionExportData,
  FeedbackTextCommentRecord,
  FeedbackTextEditRecord,
} from "./types";

type Mode = "idle" | "comment" | "text-comment" | "text-edit";

type CommentPin = {
  comment: FeedbackCommentRecord;
  foundElement: boolean;
  left: number;
  sortLeft: number;
  sortTop: number;
  top: number;
  visible: boolean;
};

type TextCommentPin = {
  foundRange: boolean;
  left: number;
  rects: Array<{
    height: number;
    left: number;
    top: number;
    width: number;
  }>;
  selectedText: string;
  sortLeft: number;
  sortTop: number;
  textComment: FeedbackTextCommentRecord;
  top: number;
  visible: boolean;
};

type TextEditPin = {
  foundElement: boolean;
  left: number;
  sortLeft: number;
  sortTop: number;
  textEdit: FeedbackTextEditRecord;
  top: number;
  visible: boolean;
};

type MarkSequenceEntry =
  | {
      createdAt: string;
      key: string;
      kind: "comment";
      sortLeft: number;
      sortTop: number;
    }
  | {
      createdAt: string;
      key: string;
      kind: "text-comment";
      sortLeft: number;
      sortTop: number;
    }
  | {
      createdAt: string;
      key: string;
      kind: "text-edit";
      sortLeft: number;
      sortTop: number;
    };

type EditingEntry =
  | { kind: "comment"; id: string; body: string }
  | { kind: "text-comment"; id: string; body: string };

type DeleteEntry =
  | { kind: "comment"; id: string }
  | { kind: "text-comment"; id: string }
  | { kind: "text-edit"; id: string };

type HoverTargetPreview = FeedbackTargetDraft;
type ModePointer = {
  x: number;
  y: number;
};

type OriginalElementState =
  | { kind: "input"; value: string }
  | { kind: "select"; value: string }
  | { kind: "text"; text: string };

type ToastState = {
  kind: "error" | "success";
  message: string;
};

const panelButtonClassName =
  "shrink-0 flex h-8 w-8 items-center justify-center rounded-full border border-[#0e2758]/15 bg-[#fffdf4] text-[#0e2758] transition hover:-translate-y-px hover:border-[#0e2758] hover:shadow-sm disabled:cursor-not-allowed disabled:opacity-50";
const titleActionButtonClassName =
  "inline-flex h-7 w-7 items-center justify-center rounded-full text-[#6b7ea6] transition hover:bg-[#f2ebd7] hover:text-[#0e2758]";
const popoverCloseButtonClassName =
  "inline-flex h-7 w-7 items-center justify-center rounded-full text-[#6b7ea6] transition hover:bg-[#f2ebd7] hover:text-[#0e2758]";
const composerButtonClassName =
  "inline-flex h-8 items-center justify-center rounded-lg px-3 text-sm font-medium transition disabled:cursor-not-allowed disabled:opacity-50";
const composerSecondaryButtonClassName = `${composerButtonClassName} border border-[#d6cfbe] bg-white text-[#4a5f8c] hover:border-[#bdb39b] hover:text-[#0e2758]`;
const composerPrimaryButtonClassName = `${composerButtonClassName} bg-[#0e2758] text-[#fffdf4] hover:-translate-y-px hover:shadow-sm`;
const composerDangerButtonClassName = `${composerButtonClassName} bg-[#b25c3b] text-[#fffdf4] hover:-translate-y-px hover:shadow-sm`;
const MARK_ROW_TOLERANCE_PX = 20;

function IconFrame({ children }: { children: ReactNode }) {
  return <span className="h-4 w-4">{children}</span>;
}

function TooltipIconButton({
  ariaLabel,
  children,
  className,
  disabled,
  onClick,
  tooltip,
  type = "button",
}: {
  ariaLabel: string;
  children: ReactNode;
  className: string;
  disabled?: boolean;
  onClick: () => void;
  tooltip: string;
  type?: "button";
}) {
  return (
    <span className="group relative inline-flex shrink-0">
      <button
        type={type}
        onClick={onClick}
        disabled={disabled}
        className={className}
        aria-label={ariaLabel}
      >
        {children}
      </button>
      <span className="pointer-events-none absolute bottom-[calc(100%+8px)] left-1/2 z-10 min-w-max -translate-x-1/2 rounded-lg bg-[#0e2758] px-2 py-1 text-xs font-medium text-white opacity-0 shadow-lg transition duration-150 group-hover:opacity-100">
        {tooltip}
      </span>
    </span>
  );
}

function TooltipMenuButton({
  children,
  disabled,
  onClick,
  showTooltip,
  tooltip,
}: {
  children: ReactNode;
  disabled?: boolean;
  onClick: () => void;
  showTooltip: boolean;
  tooltip: string;
}) {
  return (
    <div className="relative block">
      <button
        type="button"
        onClick={onClick}
        disabled={disabled}
        className="block min-h-[3.5rem] w-full px-3 py-2.5 text-left text-sm leading-5 whitespace-normal text-[#0e2758] transition hover:bg-[#fff6d5] focus:bg-[#fff6d5] focus:outline-none disabled:cursor-not-allowed disabled:opacity-50"
      >
        {children}
      </button>
      <span
        className={`pointer-events-none absolute top-1/2 left-[calc(100%+12px)] z-30 w-56 -translate-y-1/2 rounded-lg bg-[#0e2758] px-2.5 py-2 text-xs leading-5 font-medium text-white shadow-lg transition duration-150 ${
          showTooltip ? "opacity-100" : "opacity-0"
        }`}
      >
        {tooltip}
      </span>
    </div>
  );
}

function RenameIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
    >
      <path d="m4 20 4.2-1 9.6-9.6a1.8 1.8 0 0 0 0-2.6l-.6-.6a1.8 1.8 0 0 0-2.6 0L5 15.8 4 20Z" />
      <path d="M13.5 7.5 16.5 10.5" />
    </svg>
  );
}

function ForkIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
    >
      <path d="M10 18a2 2 0 1 0 4 0a2 2 0 1 0 -4 0" />
      <path d="M5 6a2 2 0 1 0 4 0a2 2 0 1 0 -4 0" />
      <path d="M15 6a2 2 0 1 0 4 0a2 2 0 1 0 -4 0" />
      <path d="M7 8v2a2 2 0 0 0 2 2h6a2 2 0 0 0 2 -2v-2" />
      <path d="M12 12v4" />
    </svg>
  );
}

function ShareIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
    >
      <circle cx="6" cy="12" r="2.35" />
      <circle cx="17.5" cy="6.5" r="2.35" />
      <circle cx="17.5" cy="17.5" r="2.35" />
      <path d="M8.2 10.95 15.3 7.55" />
      <path d="M8.2 13.05 15.3 16.45" />
    </svg>
  );
}

function TrashIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
    >
      <path d="M4.5 7.5h15" />
      <path d="M9.5 4.5h5" />
      <path d="M8 7.5v10a1.5 1.5 0 0 0 1.5 1.5h5A1.5 1.5 0 0 0 16 17.5v-10" />
      <path d="M10 10.5v5" />
      <path d="M14 10.5v5" />
    </svg>
  );
}

function CommentIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
    >
      <circle cx="12" cy="12" r="3.5" />
      <path d="M12 2.75v3" />
      <path d="M12 18.25v3" />
      <path d="M2.75 12h3" />
      <path d="M18.25 12h3" />
    </svg>
  );
}

function TextEditIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
    >
      <path d="M4.5 6.5h8" />
      <path d="M8.5 6.5v11" />
      <path d="M6.5 17.5h4" />
      <path d="m14.2 18.6 4.3-4.3a1.6 1.6 0 0 0 0-2.3l-.4-.4a1.6 1.6 0 0 0-2.3 0l-4.3 4.3-.6 3.1 3.3-.4Z" />
    </svg>
  );
}

function TextCommentIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
    >
      <path d="M4.5 6.5h10" />
      <path d="M4.5 17.5h7" />
      <rect
        x="4.5"
        y="9"
        width="9"
        height="4.5"
        rx="1"
        fill="currentColor"
        opacity="0.18"
        stroke="none"
      />
      <path d="M16.5 10.5h2a1.5 1.5 0 0 1 1.5 1.5v2a1.5 1.5 0 0 1-1.5 1.5h-1.3L15 17.5V12a1.5 1.5 0 0 1 1.5-1.5Z" />
    </svg>
  );
}

function CloseIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
    >
      <path d="m6 6 12 12" />
      <path d="M18 6 6 18" />
    </svg>
  );
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(Math.max(value, min), max);
}

function currentViewportRect(target: {
  rectHeight: number;
  rectWidth: number;
  rectX: number;
  rectY: number;
  viewportHeight: number;
  viewportWidth: number;
}) {
  if (typeof window === "undefined") {
    return {
      left: target.rectX,
      top: target.rectY,
      width: target.rectWidth,
      height: target.rectHeight,
    };
  }

  return {
    left:
      target.viewportWidth > 0
        ? Math.round((target.rectX / target.viewportWidth) * window.innerWidth)
        : target.rectX,
    top:
      target.viewportHeight > 0
        ? Math.round(
            (target.rectY / target.viewportHeight) * window.innerHeight,
          )
        : target.rectY,
    width:
      target.viewportWidth > 0
        ? Math.round(
            (target.rectWidth / target.viewportWidth) * window.innerWidth,
          )
        : target.rectWidth,
    height:
      target.viewportHeight > 0
        ? Math.round(
            (target.rectHeight / target.viewportHeight) * window.innerHeight,
          )
        : target.rectHeight,
  };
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

function buildPinPosition(target: {
  rectHeight: number;
  rectWidth: number;
  rectX: number;
  rectY: number;
  selector: string;
  viewportHeight: number;
  viewportWidth: number;
}): {
  foundElement: boolean;
  left: number;
  sortLeft: number;
  sortTop: number;
  top: number;
  visible: boolean;
} {
  if (typeof window === "undefined") {
    return {
      foundElement: false,
      left: 8,
      sortLeft: 0,
      sortTop: 0,
      top: 8,
      visible: true,
    };
  }

  const element = resolveFeedbackElement(target.selector);
  if (element) {
    const rect = element.getBoundingClientRect();
    return {
      foundElement: true,
      left: Math.round(rect.right + 8),
      sortLeft: Math.round(rect.left + window.scrollX),
      sortTop: Math.round(rect.top + window.scrollY),
      top: Math.round(rect.top - 8),
      visible: isViewportRectVisible(rect),
    };
  }

  const fallbackRect = currentViewportRect(target);
  return {
    foundElement: false,
    left: Math.round(fallbackRect.left + fallbackRect.width + 8),
    sortLeft: Math.round(fallbackRect.left + window.scrollX),
    sortTop: Math.round(fallbackRect.top + window.scrollY),
    top: Math.round(fallbackRect.top - 8),
    visible: isViewportRectVisible(fallbackRect),
  };
}

function formatRelativeTime(timestamp: string): string {
  return formatDistanceToNow(new Date(timestamp), { addSuffix: true });
}

type DiffSegment = {
  changed: boolean;
  text: string;
};

type InlineDiffSegment = {
  kind: "added" | "deleted" | "unchanged";
  text: string;
};

function tokenizeDiffText(text: string): string[] {
  return text.match(/\s+|[^\s]+/g) ?? [];
}

function pushDiffSegment(
  segments: DiffSegment[],
  text: string,
  changed: boolean,
) {
  if (!text) {
    return;
  }

  const previousSegment = segments.at(-1);
  if (previousSegment && previousSegment.changed === changed) {
    previousSegment.text += text;
    return;
  }

  segments.push({ text, changed });
}

function pushInlineDiffSegment(
  segments: InlineDiffSegment[],
  text: string,
  kind: InlineDiffSegment["kind"],
) {
  if (!text) {
    return;
  }

  const previousSegment = segments.at(-1);
  if (previousSegment && previousSegment.kind === kind) {
    previousSegment.text += text;
    return;
  }

  segments.push({ text, kind });
}

function buildTextDiff(
  beforeText: string,
  afterText: string,
): {
  afterSegments: DiffSegment[];
  beforeSegments: DiffSegment[];
  inlineSegments: InlineDiffSegment[];
} {
  const beforeTokens = tokenizeDiffText(beforeText);
  const afterTokens = tokenizeDiffText(afterText);
  const dp = Array.from({ length: beforeTokens.length + 1 }, () =>
    Array(afterTokens.length + 1).fill(0),
  );

  for (
    let beforeIndex = beforeTokens.length - 1;
    beforeIndex >= 0;
    beforeIndex -= 1
  ) {
    for (
      let afterIndex = afterTokens.length - 1;
      afterIndex >= 0;
      afterIndex -= 1
    ) {
      dp[beforeIndex][afterIndex] =
        beforeTokens[beforeIndex] === afterTokens[afterIndex]
          ? dp[beforeIndex + 1]![afterIndex + 1]! + 1
          : Math.max(
              dp[beforeIndex + 1]![afterIndex]!,
              dp[beforeIndex]![afterIndex + 1]!,
            );
    }
  }

  const beforeSegments: DiffSegment[] = [];
  const afterSegments: DiffSegment[] = [];
  const inlineSegments: InlineDiffSegment[] = [];
  let beforeIndex = 0;
  let afterIndex = 0;

  while (beforeIndex < beforeTokens.length && afterIndex < afterTokens.length) {
    if (beforeTokens[beforeIndex] === afterTokens[afterIndex]) {
      pushDiffSegment(beforeSegments, beforeTokens[beforeIndex]!, false);
      pushDiffSegment(afterSegments, afterTokens[afterIndex]!, false);
      pushInlineDiffSegment(
        inlineSegments,
        beforeTokens[beforeIndex]!,
        "unchanged",
      );
      beforeIndex += 1;
      afterIndex += 1;
      continue;
    }

    if (
      dp[beforeIndex + 1]![afterIndex]! >= dp[beforeIndex]![afterIndex + 1]!
    ) {
      pushDiffSegment(beforeSegments, beforeTokens[beforeIndex]!, true);
      pushInlineDiffSegment(
        inlineSegments,
        beforeTokens[beforeIndex]!,
        "deleted",
      );
      beforeIndex += 1;
      continue;
    }

    pushDiffSegment(afterSegments, afterTokens[afterIndex]!, true);
    pushInlineDiffSegment(inlineSegments, afterTokens[afterIndex]!, "added");
    afterIndex += 1;
  }

  while (beforeIndex < beforeTokens.length) {
    pushDiffSegment(beforeSegments, beforeTokens[beforeIndex]!, true);
    pushInlineDiffSegment(
      inlineSegments,
      beforeTokens[beforeIndex]!,
      "deleted",
    );
    beforeIndex += 1;
  }

  while (afterIndex < afterTokens.length) {
    pushDiffSegment(afterSegments, afterTokens[afterIndex]!, true);
    pushInlineDiffSegment(inlineSegments, afterTokens[afterIndex]!, "added");
    afterIndex += 1;
  }

  return { beforeSegments, afterSegments, inlineSegments };
}

function renderDiffSegments(
  segments: DiffSegment[],
  changedClassName: string,
): ReactNode {
  return segments.map((segment, index) =>
    segment.changed ? (
      <span key={index} className={changedClassName}>
        {segment.text}
      </span>
    ) : (
      <span key={index}>{segment.text}</span>
    ),
  );
}

function renderInlineTextDiff(
  element: HTMLElement,
  segments: InlineDiffSegment[],
) {
  const fragment = document.createDocumentFragment();

  for (const segment of segments) {
    if (segment.kind === "unchanged") {
      fragment.append(document.createTextNode(segment.text));
      continue;
    }

    const span = document.createElement("span");
    span.textContent = segment.text;
    if (segment.kind === "added") {
      span.dataset.feedbackTextEditAdded = "true";
    } else {
      span.dataset.feedbackTextEditDeleted = "true";
    }
    fragment.append(span);
  }

  element.replaceChildren(fragment);
}

function formatClipboardAuthorName(actor: { name: string | null }): string {
  return actor.name ?? "Unknown";
}

function formatFeedbackSessionForClipboard(
  sessionExport: FeedbackSessionExportData,
): string {
  const marks = [
    ...sessionExport.comments.map((comment) => ({
      createdAt: comment.createdAt,
      kindOrder: 0,
      mark: {
        type: "elementComment",
        pageRoute: comment.pageRoute,
        target: {
          selector: comment.selector,
          targetText: comment.targetText,
        },
        comment: comment.body,
        authorName: formatClipboardAuthorName(comment.author),
      },
    })),
    ...sessionExport.textComments.map((textComment) => ({
      createdAt: textComment.createdAt,
      kindOrder: 1,
      mark: {
        type: "textComment",
        pageRoute: textComment.pageRoute,
        target: {
          anchorSelector: textComment.anchorSelector,
          selectedText: textComment.selectedText,
          quotePrefix: textComment.quotePrefix,
          quoteSuffix: textComment.quoteSuffix,
          startOffset: textComment.startOffset,
          endOffset: textComment.endOffset,
        },
        comment: textComment.body,
        authorName: formatClipboardAuthorName(textComment.author),
      },
    })),
    ...sessionExport.textEdits.map((textEdit) => ({
      createdAt: textEdit.createdAt,
      kindOrder: 2,
      mark: {
        type: "textEdit",
        pageRoute: textEdit.pageRoute,
        target: {
          selector: textEdit.selector,
          targetText: textEdit.targetText,
        },
        change: {
          beforeText: textEdit.beforeText,
          afterText: textEdit.afterText,
        },
        authorName: formatClipboardAuthorName(textEdit.author),
      },
    })),
  ].sort((entryA, entryB) => {
    const pageRouteDiff = entryA.mark.pageRoute.localeCompare(
      entryB.mark.pageRoute,
    );
    if (pageRouteDiff !== 0) {
      return pageRouteDiff;
    }

    const createdAtDiff =
      new Date(entryA.createdAt).getTime() -
      new Date(entryB.createdAt).getTime();
    if (createdAtDiff !== 0) {
      return createdAtDiff;
    }

    return entryA.kindOrder - entryB.kindOrder;
  });

  return JSON.stringify(
    {
      contextForAgent:
        "These are feedback annotations on the softmax.com website.",
      marks: marks.map((entry) => entry.mark),
    },
    null,
    2,
  );
}

async function writeClipboardText(text: string): Promise<boolean> {
  if (
    typeof window === "undefined" ||
    !window.isSecureContext ||
    typeof navigator === "undefined" ||
    !navigator.clipboard
  ) {
    return false;
  }

  return navigator.clipboard.writeText(text).then(
    () => true,
    () => false,
  );
}

export function FeedbackWidget({
  onClose,
  pageRoute,
  sessionId,
  viewerId,
}: {
  onClose: () => void;
  pageRoute: string;
  sessionId: string;
  viewerId: string;
}) {
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isSavingComment, setIsSavingComment] = useState(false);
  const [mode, setMode] = useState<Mode>("idle");
  const [page, setPage] = useState<FeedbackPageData | null>(null);
  const [pendingCommentBody, setPendingCommentBody] = useState("");
  const [pendingCommentTarget, setPendingCommentTarget] =
    useState<FeedbackTargetDraft | null>(null);
  const [pendingTextCommentTarget, setPendingTextCommentTarget] =
    useState<FeedbackTextCommentDraft | null>(null);
  const [hoverTargetPreview, setHoverTargetPreview] =
    useState<HoverTargetPreview | null>(null);
  const [modePointer, setModePointer] = useState<ModePointer | null>(null);
  const [positionTick, setPositionTick] = useState(0);
  const [selectedCommentId, setSelectedCommentId] = useState<string | null>(
    null,
  );
  const [selectedTextCommentId, setSelectedTextCommentId] = useState<
    string | null
  >(null);
  const [selectedTextEditId, setSelectedTextEditId] = useState<string | null>(
    null,
  );
  const [isForkingSession, setIsForkingSession] = useState(false);
  const [editingEntry, setEditingEntry] = useState<EditingEntry | null>(null);
  const [deleteEntry, setDeleteEntry] = useState<DeleteEntry | null>(null);
  const [isMutatingEntry, setIsMutatingEntry] = useState(false);
  const [guidanceMessage, setGuidanceMessage] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [shareMenuOpen, setShareMenuOpen] = useState(false);
  const [showShareMenuTooltips, setShowShareMenuTooltips] = useState(false);
  const [shareAction, setShareAction] = useState<"link" | "marks" | null>(null);
  const [toast, setToast] = useState<ToastState | null>(null);
  const activeInlineEditRef = useRef<{
    cancel: (revert: boolean) => void;
    element: HTMLElement;
  } | null>(null);
  const commentDetailRef = useRef<HTMLDivElement | null>(null);
  const textCommentDetailRef = useRef<HTMLDivElement | null>(null);
  const textEditDetailRef = useRef<HTMLDivElement | null>(null);
  const shareMenuRef = useRef<HTMLDivElement | null>(null);
  const widgetRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function loadPage() {
      setIsLoading(true);
      setErrorMessage(null);

      const nextPage = await fetchFeedbackPage(sessionId, pageRoute);
      if (cancelled) {
        return;
      }

      if (nextPage.error || !nextPage.data) {
        setPage(null);
        setErrorMessage(nextPage.error ?? "Unable to load feedback");
      } else {
        setPage(nextPage.data);
        setSelectedCommentId((current) =>
          nextPage.data.comments.some((comment) => comment.id === current)
            ? current
            : null,
        );
        setSelectedTextCommentId((current) =>
          nextPage.data.textComments.some(
            (textComment) => textComment.id === current,
          )
            ? current
            : null,
        );
        setSelectedTextEditId((current) =>
          nextPage.data.textEdits.some((textEdit) => textEdit.id === current)
            ? current
            : null,
        );
      }

      setIsLoading(false);
    }

    void loadPage();

    return () => {
      cancelled = true;
    };
  }, [pageRoute, sessionId]);

  useEffect(() => {
    if (!page?.session.canManage) {
      return;
    }

    void patchFeedbackSession(sessionId, { lastActiveRoute: pageRoute }).then(
      (result) => {
        if (result.error || !result.data) {
          setStatusMessage(
            result.error ?? "Unable to update the feedback session.",
          );
          return;
        }

        setPage((current) =>
          current ? { ...current, session: result.data } : current,
        );
      },
    );
  }, [page?.session.canManage, pageRoute, sessionId]);

  useEffect(() => {
    if (!selectedCommentId && !selectedTextCommentId && !selectedTextEditId) {
      return;
    }

    function onPointerDown(event: PointerEvent) {
      const target = event.target;
      if (!(target instanceof HTMLElement)) {
        return;
      }

      if (
        commentDetailRef.current?.contains(target) ||
        textCommentDetailRef.current?.contains(target) ||
        textEditDetailRef.current?.contains(target) ||
        target.closest("[data-feedback-comment-pin='true']") ||
        target.closest("[data-feedback-text-comment-pin='true']") ||
        target.closest("[data-feedback-text-edit-pin='true']")
      ) {
        return;
      }

      setSelectedCommentId(null);
      setSelectedTextCommentId(null);
      setSelectedTextEditId(null);
      clearEntryMutationState();
    }

    document.addEventListener("pointerdown", onPointerDown, true);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown, true);
    };
  }, [selectedCommentId, selectedTextCommentId, selectedTextEditId]);

  useEffect(() => {
    if (!shareMenuOpen) {
      return;
    }

    function onPointerDown(event: PointerEvent) {
      const target = event.target;
      if (!(target instanceof Node)) {
        return;
      }

      if (shareMenuRef.current?.contains(target)) {
        return;
      }

      setShareMenuOpen(false);
      setShowShareMenuTooltips(false);
    }

    document.addEventListener("pointerdown", onPointerDown, true);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown, true);
    };
  }, [shareMenuOpen]);

  useEffect(() => {
    if (!toast) {
      return;
    }

    const timeoutId = window.setTimeout(() => setToast(null), 1800);
    return () => {
      window.clearTimeout(timeoutId);
    };
  }, [toast]);

  useEffect(() => {
    if (!page) {
      return;
    }

    const latestBySelector = new Map<string, FeedbackTextEditRecord>();
    for (const textEdit of page.textEdits) {
      latestBySelector.set(textEdit.selector, textEdit);
    }

    const originalStateByElement = new Map<HTMLElement, OriginalElementState>();

    function markEditedElement(
      element: HTMLElement,
      kind: "control" | "inline-diff",
      afterText: string,
      beforeText?: string,
    ) {
      element.dataset.feedbackTextEdited = kind;
      element.dataset.feedbackTextEditAfter = afterText;
      if (beforeText !== undefined) {
        element.dataset.feedbackTextEditBefore = beforeText;
      }
    }

    function rememberOriginalState(element: HTMLElement) {
      if (originalStateByElement.has(element)) {
        return;
      }

      if (
        element instanceof HTMLInputElement ||
        element instanceof HTMLTextAreaElement
      ) {
        originalStateByElement.set(element, {
          kind: "input",
          value: element.value,
        });
        return;
      }

      if (element instanceof HTMLSelectElement) {
        originalStateByElement.set(element, {
          kind: "select",
          value: element.value,
        });
        return;
      }

      originalStateByElement.set(element, {
        kind: "text",
        text: element.textContent ?? "",
      });
    }

    function applyTextEdit(textEdit: FeedbackTextEditRecord) {
      const element = resolveFeedbackElement(textEdit.selector);
      if (!element) {
        return;
      }

      if (activeInlineEditRef.current?.element === element) {
        return;
      }

      rememberOriginalState(element);

      if (
        element instanceof HTMLInputElement ||
        element instanceof HTMLTextAreaElement
      ) {
        element.value = textEdit.afterText;
        markEditedElement(element, "control", textEdit.afterText);
        return;
      }

      if (element instanceof HTMLSelectElement) {
        const option =
          Array.from(element.options).find(
            (candidate) =>
              candidate.text === textEdit.afterText ||
              candidate.value === textEdit.afterText,
          ) ?? null;
        if (option) {
          element.value = option.value;
        }
        markEditedElement(element, "control", textEdit.afterText);
        return;
      }

      const diff = buildTextDiff(textEdit.beforeText, textEdit.afterText);
      const alreadyRenderedInlineDiff =
        element.dataset.feedbackTextEdited === "inline-diff" &&
        element.dataset.feedbackTextEditAfter === textEdit.afterText &&
        element.dataset.feedbackTextEditBefore === textEdit.beforeText &&
        (textEdit.beforeText === textEdit.afterText ||
          element.querySelector(
            "[data-feedback-text-edit-added='true'], [data-feedback-text-edit-deleted='true']",
          ) !== null);

      if (!alreadyRenderedInlineDiff) {
        renderInlineTextDiff(element, diff.inlineSegments);
      }
      markEditedElement(
        element,
        "inline-diff",
        textEdit.afterText,
        textEdit.beforeText,
      );
    }

    function applyAllTextEdits() {
      for (const textEdit of latestBySelector.values()) {
        applyTextEdit(textEdit);
      }
    }

    let frameId = 0;
    function scheduleApply() {
      if (frameId) {
        return;
      }

      frameId = window.requestAnimationFrame(() => {
        frameId = 0;
        applyAllTextEdits();
      });
    }

    applyAllTextEdits();

    const observer = new MutationObserver(scheduleApply);
    observer.observe(document.body, {
      childList: true,
      subtree: true,
      characterData: true,
    });
    window.addEventListener("resize", scheduleApply);

    return () => {
      observer.disconnect();
      window.removeEventListener("resize", scheduleApply);
      if (frameId) {
        window.cancelAnimationFrame(frameId);
      }

      for (const [element, original] of originalStateByElement.entries()) {
        if (
          original.kind === "input" &&
          (element instanceof HTMLInputElement ||
            element instanceof HTMLTextAreaElement)
        ) {
          element.value = original.value;
          continue;
        }

        if (
          original.kind === "select" &&
          element instanceof HTMLSelectElement
        ) {
          element.value = original.value;
          continue;
        }

        if (original.kind === "text") {
          element.textContent = original.text;
        }

        delete element.dataset.feedbackTextEdited;
        delete element.dataset.feedbackTextEditBefore;
        delete element.dataset.feedbackTextEditAfter;
      }
    };
  }, [page]);

  useEffect(() => {
    const style = document.createElement("style");
    style.dataset.feedbackTextEditedStyle = "true";
    style.textContent = `
      [data-feedback-text-edited="control"] {
        outline: 2px solid rgba(33, 140, 88, 0.55);
        outline-offset: 2px;
        background: rgba(144, 214, 178, 0.18);
        box-shadow: 0 0 0 1px rgba(33, 140, 88, 0.14);
      }

      [data-feedback-text-edit-added="true"] {
        border-radius: 4px;
        background: rgba(33, 140, 88, 0.2);
        color: #186543;
        box-shadow: inset 0 0 0 1px rgba(33, 140, 88, 0.14);
      }

      [data-feedback-text-edit-deleted="true"] {
        border-radius: 4px;
        background: rgba(255, 217, 207, 0.92);
        color: #9e3d1c;
        text-decoration: line-through;
        box-shadow: inset 0 0 0 1px rgba(178, 92, 59, 0.14);
      }
    `;
    document.head.append(style);

    return () => {
      style.remove();
    };
  }, []);

  useEffect(() => {
    if (!page && !pendingCommentTarget && !pendingTextCommentTarget) {
      return;
    }

    let frameId = 0;
    function schedulePositionRefresh() {
      if (frameId) {
        return;
      }

      frameId = window.requestAnimationFrame(() => {
        frameId = 0;
        setPositionTick((current) => current + 1);
      });
    }

    const observer = new MutationObserver(schedulePositionRefresh);
    observer.observe(document.body, {
      childList: true,
      subtree: true,
      characterData: true,
      attributes: true,
    });
    window.addEventListener("scroll", schedulePositionRefresh, true);
    window.addEventListener("resize", schedulePositionRefresh);
    schedulePositionRefresh();

    return () => {
      observer.disconnect();
      window.removeEventListener("scroll", schedulePositionRefresh, true);
      window.removeEventListener("resize", schedulePositionRefresh);
      if (frameId) {
        window.cancelAnimationFrame(frameId);
      }
    };
  }, [page, pendingCommentTarget, pendingTextCommentTarget]);

  useEffect(() => {
    if (!page || mode === "idle") {
      setHoverTargetPreview(null);
      setModePointer(null);
      return;
    }

    let frameId = 0;
    let lastPointerX = 0;
    let lastPointerY = 0;
    let hasPointer = false;

    function updatePreviewFromPoint(clientX: number, clientY: number) {
      const target = document.elementFromPoint(clientX, clientY);
      if (!(target instanceof HTMLElement)) {
        setHoverTargetPreview(null);
        return;
      }

      const element = findFeedbackTargetElement(target, widgetRef.current);
      if (!element) {
        setHoverTargetPreview(null);
        return;
      }

      if (mode === "text-comment") {
        setHoverTargetPreview(null);
        return;
      }

      if (mode === "text-edit" && !isFeedbackTextEditable(element)) {
        setHoverTargetPreview(null);
        return;
      }

      const draft = buildFeedbackTargetDraft(element, pageRoute);
      setHoverTargetPreview((current) => {
        if (
          current &&
          current.selector === draft.selector &&
          current.rectX === draft.rectX &&
          current.rectY === draft.rectY &&
          current.rectWidth === draft.rectWidth &&
          current.rectHeight === draft.rectHeight
        ) {
          return current;
        }

        return draft;
      });
    }

    function schedulePreviewUpdate() {
      if (!hasPointer || frameId) {
        return;
      }

      frameId = window.requestAnimationFrame(() => {
        frameId = 0;
        if (mode === "text-comment") {
          setModePointer({ x: lastPointerX, y: lastPointerY });
        }
        updatePreviewFromPoint(lastPointerX, lastPointerY);
      });
    }

    function onPointerMove(event: PointerEvent) {
      lastPointerX = event.clientX;
      lastPointerY = event.clientY;
      hasPointer = true;
      schedulePreviewUpdate();
    }

    function onPointerLeave() {
      hasPointer = false;
      setModePointer(null);
      setHoverTargetPreview(null);
    }

    function onViewportChange() {
      schedulePreviewUpdate();
    }

    document.addEventListener("pointermove", onPointerMove, true);
    document.addEventListener("pointerleave", onPointerLeave, true);
    window.addEventListener("scroll", onViewportChange, true);
    window.addEventListener("resize", onViewportChange);

    return () => {
      document.removeEventListener("pointermove", onPointerMove, true);
      document.removeEventListener("pointerleave", onPointerLeave, true);
      window.removeEventListener("scroll", onViewportChange, true);
      window.removeEventListener("resize", onViewportChange);
      if (frameId) {
        window.cancelAnimationFrame(frameId);
      }
      setModePointer(null);
      setHoverTargetPreview(null);
    };
  }, [mode, page, pageRoute]);

  useEffect(() => {
    if (mode === "idle") {
      return;
    }

    function onKeyDown(event: KeyboardEvent) {
      if (event.key !== "Escape") {
        return;
      }

      setMode("idle");
      setHoverTargetPreview(null);
    }

    document.addEventListener("keydown", onKeyDown, true);
    return () => {
      document.removeEventListener("keydown", onKeyDown, true);
    };
  }, [mode]);

  useEffect(() => {
    if (!page || mode !== "comment") {
      return;
    }

    function onClick(event: MouseEvent) {
      const target = event.target;
      if (!(target instanceof HTMLElement)) {
        return;
      }

      const element = findFeedbackTargetElement(target, widgetRef.current);
      if (!element) {
        return;
      }

      event.preventDefault();
      event.stopPropagation();

      setPendingCommentTarget(buildFeedbackTargetDraft(element, pageRoute));
      setPendingTextCommentTarget(null);
      setPendingCommentBody("");
      setGuidanceMessage("Add a comment and save it.");
      setStatusMessage(null);
      setMode("idle");
    }

    document.addEventListener("click", onClick, true);
    return () => {
      document.removeEventListener("click", onClick, true);
    };
  }, [mode, page, pageRoute]);

  useEffect(() => {
    if (!page || mode !== "text-comment") {
      return;
    }

    function onMouseUp() {
      window.requestAnimationFrame(() => {
        const selection = window.getSelection();
        if (!selection) {
          return;
        }

        const textCommentDraft = buildFeedbackTextCommentDraft(
          pageRoute,
          selection,
          widgetRef.current,
        );
        if (textCommentDraft.kind === "across-blocks") {
          setGuidanceMessage(null);
          setStatusMessage(
            "Select text within a single block to leave a comment.",
          );
          return;
        }

        if (textCommentDraft.kind !== "success") {
          return;
        }

        selection.removeAllRanges();
        setPendingCommentTarget(null);
        setPendingTextCommentTarget(textCommentDraft.draft);
        setPendingCommentBody("");
        setGuidanceMessage("Add a comment and save it.");
        setStatusMessage(null);
        setMode("idle");
      });
    }

    document.addEventListener("mouseup", onMouseUp, true);
    return () => {
      document.removeEventListener("mouseup", onMouseUp, true);
    };
  }, [mode, page, pageRoute]);

  useEffect(() => {
    if (!page || mode !== "text-edit") {
      return;
    }

    function onClick(event: MouseEvent) {
      const target = event.target;
      if (!(target instanceof HTMLElement)) {
        return;
      }

      const element = findFeedbackTargetElement(target, widgetRef.current);
      if (!element || !isFeedbackTextEditable(element)) {
        return;
      }

      event.preventDefault();
      event.stopPropagation();
      setMode("idle");
      startInlineEdit(element);
    }

    document.addEventListener("click", onClick, true);
    return () => {
      document.removeEventListener("click", onClick, true);
    };
  }, [mode, page, pageRoute]);

  useEffect(() => {
    return () => {
      activeInlineEditRef.current?.cancel(true);
      activeInlineEditRef.current = null;
    };
  }, []);

  const commentPins = useMemo<CommentPin[]>(() => {
    if (!page) {
      return [];
    }

    void positionTick;
    return page.comments.map((comment) => {
      const position = buildPinPosition(comment);
      return {
        comment,
        foundElement: position.foundElement,
        left: position.left,
        sortLeft: position.sortLeft,
        sortTop: position.sortTop,
        top: position.top,
        visible: position.visible,
      };
    });
  }, [page, positionTick]);

  const textCommentPins = useMemo<TextCommentPin[]>(() => {
    if (!page) {
      return [];
    }

    void positionTick;
    return page.textComments.map((textComment) => {
      const position = resolveFeedbackTextComment(textComment);
      return {
        textComment,
        foundRange: position.foundRange,
        left: position.left,
        top: position.top,
        rects: position.rects,
        selectedText: position.selectedText,
        sortLeft: position.sortLeft,
        sortTop: position.sortTop,
        visible: position.visible,
      };
    });
  }, [page, positionTick]);

  const textEditPins = useMemo<TextEditPin[]>(() => {
    if (!page) {
      return [];
    }

    void positionTick;
    const latestBySelector = new Map<string, FeedbackTextEditRecord>();
    for (const textEdit of page.textEdits) {
      latestBySelector.set(textEdit.selector, textEdit);
    }

    return Array.from(latestBySelector.values()).map((textEdit) => {
      const position = buildPinPosition(textEdit);
      return {
        textEdit,
        foundElement: position.foundElement,
        left: position.left,
        sortLeft: position.sortLeft,
        sortTop: position.sortTop,
        top: position.top,
        visible: position.visible,
      };
    });
  }, [page, positionTick]);

  const markSequenceNumbers = useMemo(() => {
    const entries: MarkSequenceEntry[] = [
      ...commentPins.map((commentPin) => ({
        key: `comment:${commentPin.comment.id}`,
        kind: "comment" as const,
        createdAt: commentPin.comment.createdAt,
        sortLeft: commentPin.sortLeft,
        sortTop: commentPin.sortTop,
      })),
      ...textCommentPins.map((textCommentPin) => ({
        key: `text-comment:${textCommentPin.textComment.id}`,
        kind: "text-comment" as const,
        createdAt: textCommentPin.textComment.createdAt,
        sortLeft: textCommentPin.sortLeft,
        sortTop: textCommentPin.sortTop,
      })),
      ...textEditPins.map((textEditPin) => ({
        key: `text-edit:${textEditPin.textEdit.id}`,
        kind: "text-edit" as const,
        createdAt: textEditPin.textEdit.createdAt,
        sortLeft: textEditPin.sortLeft,
        sortTop: textEditPin.sortTop,
      })),
    ];

    entries.sort((entryA, entryB) => {
      const topDiff = entryA.sortTop - entryB.sortTop;
      if (Math.abs(topDiff) > MARK_ROW_TOLERANCE_PX) {
        return topDiff;
      }

      const leftDiff = entryA.sortLeft - entryB.sortLeft;
      if (leftDiff !== 0) {
        return leftDiff;
      }

      const createdAtDiff =
        new Date(entryA.createdAt).getTime() -
        new Date(entryB.createdAt).getTime();
      if (createdAtDiff !== 0) {
        return createdAtDiff;
      }

      return entryA.key.localeCompare(entryB.key);
    });

    return new Map(entries.map((entry, index) => [entry.key, index + 1]));
  }, [commentPins, textCommentPins, textEditPins]);

  const selectedComment = page?.comments.find(
    (comment) => comment.id === selectedCommentId,
  );
  const selectedCommentPin = commentPins.find(
    (commentPin) => commentPin.comment.id === selectedCommentId,
  );
  const selectedTextComment = page?.textComments.find(
    (textComment) => textComment.id === selectedTextCommentId,
  );
  const selectedTextCommentPin = textCommentPins.find(
    (textCommentPin) => textCommentPin.textComment.id === selectedTextCommentId,
  );
  const selectedTextEdit = textEditPins.find(
    (textEditPin) => textEditPin.textEdit.id === selectedTextEditId,
  )?.textEdit;
  const selectedTextEditPin = textEditPins.find(
    (textEditPin) => textEditPin.textEdit.id === selectedTextEditId,
  );
  const canManageSession = page?.session.canManage ?? false;
  const canAnnotateSession = page !== null;
  const canMutateSelectedComment = selectedComment?.author.id === viewerId;
  const canMutateSelectedTextComment =
    selectedTextComment?.author.id === viewerId;
  const canMutateSelectedTextEdit = selectedTextEdit?.author.id === viewerId;
  const canDeleteSelectedComment =
    selectedComment != null &&
    (selectedComment.author.id === viewerId ||
      page?.session.canDelete === true);
  const canDeleteSelectedTextComment =
    selectedTextComment != null &&
    (selectedTextComment.author.id === viewerId ||
      page?.session.canDelete === true);
  const canDeleteSelectedTextEdit =
    selectedTextEdit != null &&
    (selectedTextEdit.author.id === viewerId ||
      page?.session.canDelete === true);
  const selectedTextEditDiff = useMemo(
    () =>
      selectedTextEdit
        ? buildTextDiff(selectedTextEdit.beforeText, selectedTextEdit.afterText)
        : null,
    [selectedTextEdit],
  );
  const pendingCommentPosition = pendingCommentTarget
    ? buildPinPosition(pendingCommentTarget)
    : null;
  const pendingTextCommentPosition = pendingTextCommentTarget
    ? resolveFeedbackTextComment(pendingTextCommentTarget)
    : null;
  const hoverTargetPreviewRect = hoverTargetPreview
    ? currentViewportRect(hoverTargetPreview)
    : null;
  const viewportWidth =
    typeof window === "undefined" ? 1280 : window.innerWidth;
  const viewportHeight =
    typeof window === "undefined" ? 720 : window.innerHeight;
  const showTextCommentPointer =
    mode === "text-comment" && modePointer && canAnnotateSession;
  const isEditingSelectedComment =
    editingEntry?.kind === "comment" && editingEntry.id === selectedComment?.id;
  const isEditingSelectedTextComment =
    editingEntry?.kind === "text-comment" &&
    editingEntry.id === selectedTextComment?.id;
  const isDeletingSelectedComment =
    deleteEntry?.kind === "comment" && deleteEntry.id === selectedComment?.id;
  const isDeletingSelectedTextComment =
    deleteEntry?.kind === "text-comment" &&
    deleteEntry.id === selectedTextComment?.id;
  const isDeletingSelectedTextEdit =
    deleteEntry?.kind === "text-edit" &&
    deleteEntry.id === selectedTextEdit?.id;

  function clearEntryMutationState() {
    setEditingEntry(null);
    setDeleteEntry(null);
  }

  function flashToast(kind: ToastState["kind"], message: string) {
    setToast({ kind, message });
  }

  async function refreshPageData(nextSelection?: {
    commentId?: string | null;
    textCommentId?: string | null;
    textEditId?: string | null;
  }) {
    const nextPage = await fetchFeedbackPage(sessionId, pageRoute);
    if (nextPage.error || !nextPage.data) {
      setErrorMessage(nextPage.error ?? "Unable to refresh feedback");
      return null;
    }

    setPage(nextPage.data);
    setSelectedCommentId(
      nextSelection?.commentId &&
        nextPage.data.comments.some(
          (comment) => comment.id === nextSelection.commentId,
        )
        ? nextSelection.commentId
        : null,
    );
    setSelectedTextCommentId(
      nextSelection?.textCommentId &&
        nextPage.data.textComments.some(
          (textComment) => textComment.id === nextSelection.textCommentId,
        )
        ? nextSelection.textCommentId
        : null,
    );
    setSelectedTextEditId(
      nextSelection?.textEditId &&
        nextPage.data.textEdits.some(
          (textEdit) => textEdit.id === nextSelection.textEditId,
        )
        ? nextSelection.textEditId
        : null,
    );

    return nextPage.data;
  }

  function toggleMode(nextMode: Exclude<Mode, "idle">) {
    setSelectedCommentId(null);
    setSelectedTextCommentId(null);
    setSelectedTextEditId(null);
    clearEntryMutationState();
    setPendingCommentTarget(null);
    setPendingTextCommentTarget(null);
    setPendingCommentBody("");
    setGuidanceMessage(null);
    setStatusMessage(null);
    setMode((current) => (current === nextMode ? "idle" : nextMode));
  }

  function startInlineEdit(
    element: HTMLElement,
    existingTextEdit?: FeedbackTextEditRecord,
  ) {
    activeInlineEditRef.current?.cancel(true);

    const target = buildFeedbackTargetDraft(element, pageRoute);
    const originalText =
      existingTextEdit?.afterText ?? getFeedbackTargetText(element);
    const originalBeforeText = existingTextEdit?.beforeText ?? originalText;
    let didFinish = false;

    async function finishInlineEdit(afterText: string, revert: boolean) {
      if (didFinish) {
        return;
      }

      didFinish = true;
      teardown();
      activeInlineEditRef.current = null;
      setGuidanceMessage(null);
      setStatusMessage(null);

      if (revert || afterText === originalText) {
        return;
      }

      const textEdit = existingTextEdit
        ? await updateFeedbackTextEdit(existingTextEdit.id, {
            ...target,
            afterText,
          })
        : await createFeedbackTextEdit({
            ...target,
            beforeText: originalBeforeText,
            afterText,
            sessionId,
          });
      if (textEdit.error || !textEdit.data) {
        setGuidanceMessage(null);
        setStatusMessage(textEdit.error ?? "Unable to save the text edit.");
        return;
      }

      await refreshPageData({
        textEditId: textEdit.data.id,
      });
    }

    function onEscapeKeyDown(event: KeyboardEvent) {
      if (event.key !== "Escape") {
        return;
      }

      event.preventDefault();
      activeInlineEditRef.current?.cancel(true);
    }

    let teardown = () => {};

    if (
      element instanceof HTMLInputElement ||
      element instanceof HTMLTextAreaElement
    ) {
      const originalValue = element.value;
      const onBlur = () => {
        void finishInlineEdit(element.value, false);
      };
      const onKeyDown = (event: Event) => {
        const keyboardEvent = event as KeyboardEvent;
        onEscapeKeyDown(keyboardEvent);
        if (
          keyboardEvent.key === "Enter" &&
          !(element instanceof HTMLTextAreaElement)
        ) {
          keyboardEvent.preventDefault();
          element.blur();
        }
      };

      teardown = () => {
        element.removeEventListener("blur", onBlur);
        element.removeEventListener("keydown", onKeyDown);
      };

      activeInlineEditRef.current = {
        cancel(revert) {
          if (revert) {
            element.value = originalValue;
          }
          void finishInlineEdit(element.value, revert);
        },
        element,
      };

      element.addEventListener("blur", onBlur);
      element.addEventListener("keydown", onKeyDown);
      element.focus();
      element.select();
      setGuidanceMessage("Edit the field, then blur or press Enter to save.");
      setStatusMessage(null);
      return;
    }

    if (element instanceof HTMLSelectElement) {
      const originalValue = element.value;
      const onChange = () => {
        void finishInlineEdit(getFeedbackTargetText(element), false);
      };
      const onBlur = () => {
        void finishInlineEdit(getFeedbackTargetText(element), false);
      };
      const onKeyDown = (event: Event) => {
        onEscapeKeyDown(event as KeyboardEvent);
      };

      teardown = () => {
        element.removeEventListener("change", onChange);
        element.removeEventListener("blur", onBlur);
        element.removeEventListener("keydown", onKeyDown);
      };

      activeInlineEditRef.current = {
        cancel(revert) {
          if (revert) {
            element.value = originalValue;
          }
          void finishInlineEdit(getFeedbackTargetText(element), revert);
        },
        element,
      };

      element.addEventListener("change", onChange);
      element.addEventListener("blur", onBlur);
      element.addEventListener("keydown", onKeyDown);
      element.focus();
      setGuidanceMessage("Choose a new option and it will save immediately.");
      setStatusMessage(null);
      return;
    }

    const originalContentEditable = element.contentEditable;
    const originalInnerHTML = element.innerHTML;
    const hadInlineDiff = element.dataset.feedbackTextEdited === "inline-diff";
    if (hadInlineDiff) {
      element.textContent = originalText;
    }

    const originalTextContent = hadInlineDiff
      ? originalText
      : (element.textContent ?? "");
    const onBlur = () => {
      void finishInlineEdit(element.textContent ?? "", false);
    };
    const onKeyDown = (event: Event) => {
      const keyboardEvent = event as KeyboardEvent;
      onEscapeKeyDown(keyboardEvent);
      if (keyboardEvent.key === "Enter" && !keyboardEvent.shiftKey) {
        keyboardEvent.preventDefault();
        element.blur();
      }
    };

    teardown = () => {
      element.contentEditable = originalContentEditable;
      element.removeEventListener("blur", onBlur);
      element.removeEventListener("keydown", onKeyDown);
    };

    activeInlineEditRef.current = {
      cancel(revert) {
        if (revert) {
          if (hadInlineDiff) {
            element.innerHTML = originalInnerHTML;
          } else {
            element.textContent = originalTextContent;
          }
        }
        void finishInlineEdit(
          revert ? originalText : (element.textContent ?? ""),
          revert,
        );
      },
      element,
    };

    element.contentEditable = "true";
    element.addEventListener("blur", onBlur);
    element.addEventListener("keydown", onKeyDown);
    element.focus();

    const selection = window.getSelection();
    const range = document.createRange();
    range.selectNodeContents(element);
    selection?.removeAllRanges();
    selection?.addRange(range);
    setGuidanceMessage(
      "Edit the text inline, then blur or press Enter to save.",
    );
    setStatusMessage(null);
  }

  async function savePendingElementComment() {
    if (!pendingCommentTarget || pendingCommentBody.trim().length === 0) {
      return;
    }

    setIsSavingComment(true);
    const createdComment = await createFeedbackComment({
      ...pendingCommentTarget,
      sessionId,
      body: pendingCommentBody.trim(),
    });
    if (createdComment.error || !createdComment.data) {
      setGuidanceMessage(null);
      setStatusMessage(createdComment.error ?? "Unable to save the comment.");
      setIsSavingComment(false);
      return;
    }

    await refreshPageData({
      commentId: createdComment.data.id,
    });
    setGuidanceMessage(null);
    setPendingCommentBody("");
    setPendingCommentTarget(null);
    setIsSavingComment(false);
  }

  async function savePendingTextComment() {
    if (!pendingTextCommentTarget || pendingCommentBody.trim().length === 0) {
      return;
    }

    setIsSavingComment(true);
    const createdTextComment = await createFeedbackTextComment({
      ...pendingTextCommentTarget,
      sessionId,
      body: pendingCommentBody.trim(),
    });
    if (createdTextComment.error || !createdTextComment.data) {
      setGuidanceMessage(null);
      setStatusMessage(
        createdTextComment.error ?? "Unable to save the text comment.",
      );
      setIsSavingComment(false);
      return;
    }

    await refreshPageData({
      textCommentId: createdTextComment.data.id,
    });
    setGuidanceMessage(null);
    setPendingCommentBody("");
    setPendingTextCommentTarget(null);
    setIsSavingComment(false);
  }

  async function saveEditedEntry() {
    if (!editingEntry || editingEntry.body.trim().length === 0) {
      return;
    }

    setIsMutatingEntry(true);
    const mutationResult =
      editingEntry.kind === "comment"
        ? await updateFeedbackComment(editingEntry.id, editingEntry.body.trim())
        : await updateFeedbackTextComment(
            editingEntry.id,
            editingEntry.body.trim(),
          );

    if (mutationResult.error || !mutationResult.data) {
      setStatusMessage(
        mutationResult.error ??
          (editingEntry.kind === "comment"
            ? "Unable to update the comment."
            : "Unable to update the text comment."),
      );
      setIsMutatingEntry(false);
      return;
    }

    const nextSelection =
      editingEntry.kind === "comment"
        ? { commentId: editingEntry.id }
        : { textCommentId: editingEntry.id };

    clearEntryMutationState();
    await refreshPageData(nextSelection);
    setIsMutatingEntry(false);
  }

  async function confirmDeleteEntry() {
    if (!deleteEntry) {
      return;
    }

    setIsMutatingEntry(true);
    const deleteResult =
      deleteEntry.kind === "comment"
        ? await deleteFeedbackComment(deleteEntry.id)
        : deleteEntry.kind === "text-comment"
          ? await deleteFeedbackTextComment(deleteEntry.id)
          : await deleteFeedbackTextEdit(deleteEntry.id);

    if (deleteResult.error) {
      setStatusMessage(
        deleteResult.error ??
          (deleteEntry.kind === "text-edit"
            ? "Unable to delete the text edit."
            : "Unable to delete the comment."),
      );
      setIsMutatingEntry(false);
      return;
    }

    clearEntryMutationState();
    await refreshPageData();
    setIsMutatingEntry(false);
  }

  function reopenTextEdit(textEdit: FeedbackTextEditRecord) {
    const element = resolveFeedbackElement(textEdit.selector);
    if (!element || !isFeedbackTextEditable(element)) {
      setGuidanceMessage(null);
      setStatusMessage("This edit could not be reopened on the current page.");
      return;
    }

    clearEntryMutationState();
    setSelectedTextEditId(null);
    setMode("idle");
    setGuidanceMessage(null);
    setStatusMessage(null);
    startInlineEdit(element, textEdit);
  }

  async function renameSession() {
    if (!canManageSession || !page) {
      return;
    }

    const currentSessionName = page.session.name;
    const name = window
      .prompt("Rename feedback session", currentSessionName)
      ?.trim();
    if (!name || name === currentSessionName) {
      return;
    }

    const session = await patchFeedbackSession(sessionId, { name });
    if (session.error || !session.data) {
      setStatusMessage(session.error ?? "Unable to rename the session.");
      return;
    }

    setPage((current) =>
      current ? { ...current, session: session.data } : current,
    );
  }

  async function forkSession() {
    setIsForkingSession(true);
    setShareMenuOpen(false);
    setShowShareMenuTooltips(false);
    const fork = await forkFeedbackSession(sessionId);
    setIsForkingSession(false);

    if (fork.error || !fork.data) {
      setStatusMessage(fork.error ?? "Unable to fork the feedback session.");
      return;
    }

    window.location.assign(
      buildFeedbackHref(window.location.href, fork.data.id),
    );
  }

  async function copyShareLink() {
    setShareAction("link");
    setShareMenuOpen(false);
    setShowShareMenuTooltips(false);
    const didCopy = await writeClipboardText(window.location.href);
    setShareAction(null);

    if (!didCopy) {
      flashToast("error", "Unable to copy to clipboard.");
      return;
    }

    flashToast("success", "Copied to clipboard!");
  }

  async function copyAllMarks() {
    setShareAction("marks");
    setShareMenuOpen(false);
    setShowShareMenuTooltips(false);

    const sessionExport = await fetchFeedbackSessionExport(sessionId);
    if (sessionExport.error || !sessionExport.data) {
      setShareAction(null);
      flashToast(
        "error",
        sessionExport.error ?? "Unable to copy marks to clipboard.",
      );
      return;
    }

    const didCopy = await writeClipboardText(
      formatFeedbackSessionForClipboard(sessionExport.data),
    );
    setShareAction(null);

    if (!didCopy) {
      flashToast("error", "Unable to copy to clipboard.");
      return;
    }

    flashToast("success", "Copied to clipboard!");
  }

  return (
    <>
      {showTextCommentPointer ? (
        <>
          <div
            style={{
              position: "fixed",
              left: clamp(modePointer.x - 16, 8, viewportWidth - 40),
              top: clamp(modePointer.y - 16, 8, viewportHeight - 40),
            }}
            className="pointer-events-none z-[74] h-8 w-8 rounded-full border-2 border-[#b38b10] bg-[rgba(243,202,68,0.18)] shadow-[0_0_0_1px_rgba(179,139,16,0.14)]"
          >
            <div className="absolute top-1/2 left-1/2 h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-[#b38b10]" />
          </div>
          <div
            style={{
              position: "fixed",
              left: clamp(modePointer.x + 18, 8, viewportWidth - 132),
              top: clamp(modePointer.y - 14, 8, viewportHeight - 28),
            }}
            className="pointer-events-none z-[75] rounded-full bg-[#5d4300] px-3 py-1 text-[11px] font-semibold tracking-[0.08em] text-[#fff8d8] uppercase shadow-lg"
          >
            Select text
          </div>
        </>
      ) : null}

      {hoverTargetPreviewRect ? (
        <>
          <div
            style={{
              position: "fixed",
              left: hoverTargetPreviewRect.left,
              top: hoverTargetPreviewRect.top,
              width: Math.max(hoverTargetPreviewRect.width, 12),
              height: Math.max(hoverTargetPreviewRect.height, 12),
            }}
            className="pointer-events-none z-[74] rounded-md border-2 border-[#b38b10] bg-[rgba(243,202,68,0.18)] shadow-[0_0_0_1px_rgba(179,139,16,0.14)]"
          />
          <div
            style={{
              position: "fixed",
              left: clamp(hoverTargetPreviewRect.left, 8, viewportWidth - 180),
              top: clamp(
                hoverTargetPreviewRect.top - 34,
                8,
                viewportHeight - 28,
              ),
            }}
            className="pointer-events-none z-[75] rounded-full bg-[#5d4300] px-3 py-1 text-[11px] font-semibold tracking-[0.08em] text-[#fff8d8] uppercase shadow-lg"
          >
            {mode === "comment"
              ? "Click to comment"
              : mode === "text-comment"
                ? "Select text to comment"
                : "Click to edit"}
          </div>
        </>
      ) : null}

      {commentPins
        .filter((commentPin) => commentPin.visible)
        .map(({ comment, left, top, foundElement }) => (
          <button
            key={comment.id}
            type="button"
            data-feedback-comment-pin="true"
            onClick={() => {
              clearEntryMutationState();
              setSelectedTextCommentId(null);
              setSelectedTextEditId(null);
              setSelectedCommentId((current) =>
                current === comment.id ? null : comment.id,
              );
            }}
            style={{ left, top, position: "fixed" }}
            className={`z-[80] flex h-6 w-6 items-center justify-center rounded-full border text-xs font-bold shadow-md ${
              foundElement
                ? "border-[#0e2758] bg-[#0e2758] text-[#fffdf4]"
                : "border-[#b25c3b] bg-[#fff3ec] text-[#b25c3b]"
            }`}
          >
            {markSequenceNumbers.get(`comment:${comment.id}`)}
          </button>
        ))}

      {textCommentPins.flatMap((textCommentPin) =>
        textCommentPin.rects.map((rect, index) => (
          <div
            key={`${textCommentPin.textComment.id}-${index}`}
            style={{
              position: "fixed",
              left: rect.left,
              top: rect.top,
              width: Math.max(rect.width, 2),
              height: Math.max(rect.height, 12),
            }}
            className={`pointer-events-none z-[76] rounded-[4px] ${
              selectedTextCommentId === textCommentPin.textComment.id
                ? "bg-[rgba(82,133,244,0.34)] shadow-[0_0_0_1px_rgba(45,107,228,0.22)]"
                : "bg-[rgba(82,133,244,0.18)]"
            }`}
          />
        )),
      )}

      {textCommentPins
        .filter((textCommentPin) => textCommentPin.visible)
        .map(({ foundRange, left, textComment, top }) => (
          <button
            key={textComment.id}
            type="button"
            data-feedback-text-comment-pin="true"
            onClick={() => {
              clearEntryMutationState();
              setSelectedCommentId(null);
              setSelectedTextEditId(null);
              setSelectedTextCommentId((current) =>
                current === textComment.id ? null : textComment.id,
              );
            }}
            style={{ left, top, position: "fixed" }}
            className={`z-[80] flex h-6 min-w-6 items-center justify-center rounded-full border px-1.5 text-xs font-bold shadow-md ${
              foundRange
                ? "border-[#0e2758] bg-[#0e2758] text-[#fffdf4]"
                : "border-[#b25c3b] bg-[#fff3ec] text-[#b25c3b]"
            }`}
          >
            {markSequenceNumbers.get(`text-comment:${textComment.id}`)}
          </button>
        ))}

      {textEditPins
        .filter((textEditPin) => textEditPin.visible)
        .map(({ foundElement, left, textEdit, top }) => (
          <button
            key={textEdit.id}
            type="button"
            data-feedback-text-edit-pin="true"
            onClick={() => {
              clearEntryMutationState();
              setSelectedCommentId(null);
              setSelectedTextCommentId(null);
              setSelectedTextEditId((current) =>
                current === textEdit.id ? null : textEdit.id,
              );
            }}
            style={{ left, top, position: "fixed" }}
            className={`z-[80] flex h-6 min-w-6 items-center justify-center rounded-full border px-1.5 text-xs font-bold shadow-md ${
              foundElement
                ? "border-[#0e2758] bg-[#0e2758] text-[#fffdf4]"
                : "border-[#b25c3b] bg-[#fff3ec] text-[#b25c3b]"
            }`}
            aria-label="View text edit"
          >
            {markSequenceNumbers.get(`text-edit:${textEdit.id}`)}
          </button>
        ))}

      {selectedComment && selectedCommentPin?.visible ? (
        <div
          ref={commentDetailRef}
          style={{
            position: "fixed",
            left: clamp(
              selectedCommentPin.left + 28,
              8,
              window.innerWidth - 360,
            ),
            top: clamp(selectedCommentPin.top, 8, window.innerHeight - 220),
          }}
          className="z-[90] w-[min(340px,calc(100vw-16px))] rounded-2xl border border-[#0e2758]/15 bg-white p-3 shadow-[0_22px_50px_rgba(14,39,88,0.16)]"
        >
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold text-[#0e2758]">
                {selectedComment.author.name ?? "Unknown"}
              </p>
              <p className="text-xs text-[#6b7ea6]">
                {formatRelativeTime(selectedComment.createdAt)}
              </p>
            </div>
            {(canMutateSelectedComment || canDeleteSelectedComment) &&
            !isEditingSelectedComment ? (
              <div className="flex items-center gap-1">
                {!isDeletingSelectedComment ? (
                  <>
                    {canMutateSelectedComment ? (
                      <TooltipIconButton
                        ariaLabel="Edit comment"
                        className={popoverCloseButtonClassName}
                        onClick={() => {
                          setDeleteEntry(null);
                          setEditingEntry({
                            kind: "comment",
                            id: selectedComment.id,
                            body: selectedComment.body,
                          });
                        }}
                        tooltip="Edit comment"
                      >
                        <IconFrame>
                          <RenameIcon />
                        </IconFrame>
                      </TooltipIconButton>
                    ) : null}
                    {canDeleteSelectedComment ? (
                      <TooltipIconButton
                        ariaLabel="Delete comment"
                        className={popoverCloseButtonClassName}
                        onClick={() => {
                          setEditingEntry(null);
                          setDeleteEntry({
                            kind: "comment",
                            id: selectedComment.id,
                          });
                        }}
                        tooltip="Delete comment"
                      >
                        <IconFrame>
                          <TrashIcon />
                        </IconFrame>
                      </TooltipIconButton>
                    ) : null}
                  </>
                ) : null}
              </div>
            ) : null}
          </div>
          {isEditingSelectedComment ? (
            <textarea
              value={editingEntry.body}
              onChange={(event) =>
                setEditingEntry((current) =>
                  current?.kind === "comment"
                    ? { ...current, body: event.target.value }
                    : current,
                )
              }
              rows={4}
              className="mt-3 w-full rounded-lg border border-[#d6cfbe] px-3 py-2 text-sm text-[#0e2758] outline-none focus:border-[#0e2758]"
            />
          ) : (
            <p className="mt-3 text-sm whitespace-pre-wrap text-[#0e2758]">
              {selectedComment.body}
            </p>
          )}
          {canMutateSelectedComment || canDeleteSelectedComment ? (
            <div className="mt-3 flex flex-wrap items-center justify-end gap-2">
              {isEditingSelectedComment ? (
                <>
                  <button
                    type="button"
                    onClick={clearEntryMutationState}
                    disabled={isMutatingEntry}
                    className={composerSecondaryButtonClassName}
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={() => void saveEditedEntry()}
                    disabled={
                      isMutatingEntry || editingEntry.body.trim().length === 0
                    }
                    className={composerPrimaryButtonClassName}
                  >
                    {isMutatingEntry ? "Saving..." : "Save"}
                  </button>
                </>
              ) : isDeletingSelectedComment ? (
                <>
                  <span className="mr-auto text-xs text-[#6b7ea6]">
                    Delete this comment?
                  </span>
                  <button
                    type="button"
                    onClick={clearEntryMutationState}
                    disabled={isMutatingEntry}
                    className={composerSecondaryButtonClassName}
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={() => void confirmDeleteEntry()}
                    disabled={isMutatingEntry}
                    className={composerDangerButtonClassName}
                  >
                    {isMutatingEntry ? "Deleting..." : "Delete"}
                  </button>
                </>
              ) : null}
            </div>
          ) : null}
        </div>
      ) : null}

      {selectedTextComment && selectedTextCommentPin?.visible ? (
        <div
          ref={textCommentDetailRef}
          style={{
            position: "fixed",
            left: clamp(
              selectedTextCommentPin.left + 32,
              8,
              window.innerWidth - 380,
            ),
            top: clamp(selectedTextCommentPin.top, 8, window.innerHeight - 240),
          }}
          className="z-[90] w-[min(360px,calc(100vw-16px))] rounded-2xl border border-[#0e2758]/15 bg-white p-3 shadow-[0_22px_50px_rgba(14,39,88,0.16)]"
        >
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold text-[#0e2758]">
                {selectedTextComment.author.name ?? "Unknown"}
              </p>
              <p className="text-xs text-[#6b7ea6]">
                {formatRelativeTime(selectedTextComment.createdAt)}
              </p>
            </div>
            {(canMutateSelectedTextComment || canDeleteSelectedTextComment) &&
            !isEditingSelectedTextComment ? (
              <div className="flex items-center gap-1">
                {!isDeletingSelectedTextComment ? (
                  <>
                    {canMutateSelectedTextComment ? (
                      <TooltipIconButton
                        ariaLabel="Edit text comment"
                        className={popoverCloseButtonClassName}
                        onClick={() => {
                          setDeleteEntry(null);
                          setEditingEntry({
                            kind: "text-comment",
                            id: selectedTextComment.id,
                            body: selectedTextComment.body,
                          });
                        }}
                        tooltip="Edit text comment"
                      >
                        <IconFrame>
                          <RenameIcon />
                        </IconFrame>
                      </TooltipIconButton>
                    ) : null}
                    {canDeleteSelectedTextComment ? (
                      <TooltipIconButton
                        ariaLabel="Delete text comment"
                        className={popoverCloseButtonClassName}
                        onClick={() => {
                          setEditingEntry(null);
                          setDeleteEntry({
                            kind: "text-comment",
                            id: selectedTextComment.id,
                          });
                        }}
                        tooltip="Delete text comment"
                      >
                        <IconFrame>
                          <TrashIcon />
                        </IconFrame>
                      </TooltipIconButton>
                    ) : null}
                  </>
                ) : null}
              </div>
            ) : null}
          </div>
          <p className="mt-3 rounded-xl bg-[#eef4ff] px-3 py-2 text-sm text-[#0e2758]">
            “{selectedTextCommentPin.selectedText}”
          </p>
          {!selectedTextCommentPin.foundRange ? (
            <p className="mt-3 text-xs text-[#b25c3b]">
              This text selection could not be re-anchored on the current page.
            </p>
          ) : null}
          {isEditingSelectedTextComment ? (
            <textarea
              value={editingEntry.body}
              onChange={(event) =>
                setEditingEntry((current) =>
                  current?.kind === "text-comment"
                    ? { ...current, body: event.target.value }
                    : current,
                )
              }
              rows={4}
              className="mt-3 w-full rounded-lg border border-[#d6cfbe] px-3 py-2 text-sm text-[#0e2758] outline-none focus:border-[#0e2758]"
            />
          ) : (
            <p className="mt-3 text-sm whitespace-pre-wrap text-[#0e2758]">
              {selectedTextComment.body}
            </p>
          )}
          {canMutateSelectedTextComment || canDeleteSelectedTextComment ? (
            <div className="mt-3 flex flex-wrap items-center justify-end gap-2">
              {isEditingSelectedTextComment ? (
                <>
                  <button
                    type="button"
                    onClick={clearEntryMutationState}
                    disabled={isMutatingEntry}
                    className={composerSecondaryButtonClassName}
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={() => void saveEditedEntry()}
                    disabled={
                      isMutatingEntry || editingEntry.body.trim().length === 0
                    }
                    className={composerPrimaryButtonClassName}
                  >
                    {isMutatingEntry ? "Saving..." : "Save"}
                  </button>
                </>
              ) : isDeletingSelectedTextComment ? (
                <>
                  <span className="mr-auto text-xs text-[#6b7ea6]">
                    Delete this comment?
                  </span>
                  <button
                    type="button"
                    onClick={clearEntryMutationState}
                    disabled={isMutatingEntry}
                    className={composerSecondaryButtonClassName}
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={() => void confirmDeleteEntry()}
                    disabled={isMutatingEntry}
                    className={composerDangerButtonClassName}
                  >
                    {isMutatingEntry ? "Deleting..." : "Delete"}
                  </button>
                </>
              ) : null}
            </div>
          ) : null}
        </div>
      ) : null}

      {selectedTextEdit && selectedTextEditPin?.visible ? (
        <div
          ref={textEditDetailRef}
          style={{
            position: "fixed",
            left: clamp(
              selectedTextEditPin.left + 28,
              8,
              window.innerWidth - 380,
            ),
            top: clamp(selectedTextEditPin.top, 8, window.innerHeight - 280),
          }}
          className="z-[90] w-[min(360px,calc(100vw-16px))] rounded-2xl border border-[#218c58]/20 bg-white p-3 shadow-[0_22px_50px_rgba(14,39,88,0.16)]"
        >
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold text-[#0e2758]">
                {selectedTextEdit.author.name ?? "Unknown"}
              </p>
              <p className="text-xs text-[#6b7ea6]">
                {formatRelativeTime(selectedTextEdit.createdAt)}
              </p>
            </div>
            {canMutateSelectedTextEdit || canDeleteSelectedTextEdit ? (
              <div className="flex items-center gap-1">
                {canMutateSelectedTextEdit &&
                selectedTextEditPin.foundElement ? (
                  <TooltipIconButton
                    ariaLabel="Edit change"
                    className={popoverCloseButtonClassName}
                    onClick={() => reopenTextEdit(selectedTextEdit)}
                    tooltip="Edit change"
                  >
                    <IconFrame>
                      <TextEditIcon />
                    </IconFrame>
                  </TooltipIconButton>
                ) : null}
                {canDeleteSelectedTextEdit ? (
                  <TooltipIconButton
                    ariaLabel="Delete change"
                    className={popoverCloseButtonClassName}
                    onClick={() => {
                      setEditingEntry(null);
                      setDeleteEntry({
                        kind: "text-edit",
                        id: selectedTextEdit.id,
                      });
                    }}
                    tooltip="Delete change"
                  >
                    <IconFrame>
                      <TrashIcon />
                    </IconFrame>
                  </TooltipIconButton>
                ) : null}
              </div>
            ) : null}
          </div>
          {!selectedTextEditPin.foundElement ? (
            <p className="mt-3 text-xs text-[#b25c3b]">
              This edit could not be re-anchored on the current page.
            </p>
          ) : null}
          <div className="mt-3 space-y-2">
            <div className="rounded-lg border border-[#b25c3b]/15 bg-[#fff3ec] px-3 py-2">
              <p className="text-[11px] font-semibold tracking-[0.08em] text-[#b25c3b] uppercase">
                Before
              </p>
              <p className="mt-1 text-sm whitespace-pre-wrap text-[#7d3e24]">
                {selectedTextEditDiff
                  ? renderDiffSegments(
                      selectedTextEditDiff.beforeSegments,
                      "rounded-[4px] bg-[#ffd9cf] px-[1px] text-[#9e3d1c]",
                    )
                  : selectedTextEdit.beforeText}
              </p>
            </div>
            <div className="rounded-lg border border-[#218c58]/15 bg-[rgba(144,214,178,0.18)] px-3 py-2">
              <p className="text-[11px] font-semibold tracking-[0.08em] text-[#218c58] uppercase">
                After
              </p>
              <p className="mt-1 text-sm whitespace-pre-wrap text-[#186543]">
                {selectedTextEditDiff
                  ? renderDiffSegments(
                      selectedTextEditDiff.afterSegments,
                      "rounded-[4px] bg-[rgba(33,140,88,0.2)] px-[1px] text-[#186543]",
                    )
                  : selectedTextEdit.afterText}
              </p>
            </div>
          </div>
          {canDeleteSelectedTextEdit ? (
            <div className="mt-3 flex flex-wrap items-center justify-end gap-2">
              {isDeletingSelectedTextEdit ? (
                <>
                  <span className="mr-auto text-xs text-[#6b7ea6]">
                    Delete this change?
                  </span>
                  <button
                    type="button"
                    onClick={clearEntryMutationState}
                    disabled={isMutatingEntry}
                    className={composerSecondaryButtonClassName}
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    onClick={() => void confirmDeleteEntry()}
                    disabled={isMutatingEntry}
                    className={composerDangerButtonClassName}
                  >
                    {isMutatingEntry ? "Deleting..." : "Delete"}
                  </button>
                </>
              ) : null}
            </div>
          ) : null}
        </div>
      ) : null}

      {pendingCommentTarget && pendingCommentPosition ? (
        <div
          style={{
            position: "fixed",
            left: clamp(
              pendingCommentPosition.left,
              8,
              window.innerWidth - 320,
            ),
            top: clamp(
              pendingCommentPosition.top + 28,
              8,
              window.innerHeight - 220,
            ),
          }}
          className="z-[90] w-[min(320px,calc(100vw-16px))] rounded-xl border border-[#0e2758]/15 bg-white p-3 shadow-[0_22px_50px_rgba(14,39,88,0.16)]"
        >
          <p className="mb-2 text-xs font-semibold tracking-[0.08em] text-[#4a5f8c] uppercase">
            New comment
          </p>
          <textarea
            value={pendingCommentBody}
            onChange={(event) => setPendingCommentBody(event.target.value)}
            rows={4}
            className="w-full rounded-lg border border-[#d6cfbe] px-3 py-2 text-sm text-[#0e2758] outline-none focus:border-[#0e2758]"
            placeholder="Leave feedback about this element..."
          />
          <div className="mt-2.5 flex items-center justify-end gap-2">
            <button
              type="button"
              onClick={() => {
                setPendingCommentTarget(null);
                setPendingTextCommentTarget(null);
                setPendingCommentBody("");
                setGuidanceMessage(null);
              }}
              className={composerSecondaryButtonClassName}
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={() => void savePendingElementComment()}
              disabled={
                isSavingComment || pendingCommentBody.trim().length === 0
              }
              className={composerPrimaryButtonClassName}
            >
              {isSavingComment ? "Saving..." : "Save"}
            </button>
          </div>
        </div>
      ) : null}

      {pendingTextCommentTarget && pendingTextCommentPosition ? (
        <div
          style={{
            position: "fixed",
            left: clamp(
              pendingTextCommentPosition.left,
              8,
              window.innerWidth - 340,
            ),
            top: clamp(
              pendingTextCommentPosition.top + 28,
              8,
              window.innerHeight - 260,
            ),
          }}
          className="z-[90] w-[min(340px,calc(100vw-16px))] rounded-xl border border-[#0e2758]/15 bg-white p-3 shadow-[0_22px_50px_rgba(14,39,88,0.16)]"
        >
          <p className="mb-2 text-xs font-semibold tracking-[0.08em] text-[#4a5f8c] uppercase">
            New text comment
          </p>
          <p className="mb-3 rounded-lg bg-[#eef4ff] px-3 py-2 text-sm text-[#0e2758]">
            “{pendingTextCommentPosition.selectedText}”
          </p>
          <textarea
            value={pendingCommentBody}
            onChange={(event) => setPendingCommentBody(event.target.value)}
            rows={4}
            className="w-full rounded-lg border border-[#d6cfbe] px-3 py-2 text-sm text-[#0e2758] outline-none focus:border-[#0e2758]"
            placeholder="Leave feedback about this text selection..."
          />
          <div className="mt-2.5 flex items-center justify-end gap-2">
            <button
              type="button"
              onClick={() => {
                setPendingCommentTarget(null);
                setPendingTextCommentTarget(null);
                setPendingCommentBody("");
                setGuidanceMessage(null);
              }}
              className={composerSecondaryButtonClassName}
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={() => void savePendingTextComment()}
              disabled={
                isSavingComment || pendingCommentBody.trim().length === 0
              }
              className={composerPrimaryButtonClassName}
            >
              {isSavingComment ? "Saving..." : "Save"}
            </button>
          </div>
        </div>
      ) : null}

      <div className="fixed bottom-4 left-4 z-[85] inline-flex max-w-[min(520px,calc(100vw-32px))] min-w-[224px] flex-col gap-2">
        {toast ? (
          <p
            className={`pointer-events-none absolute bottom-[calc(100%+8px)] left-0 rounded-xl px-3 py-2 text-xs shadow-[0_12px_24px_rgba(14,39,88,0.14)] ${
              toast.kind === "success"
                ? "bg-[rgba(144,214,178,0.92)] text-[#186543]"
                : "bg-[#fff3ec] text-[#b25c3b]"
            }`}
          >
            {toast.message}
          </p>
        ) : null}
        <div
          ref={widgetRef}
          data-feedback-widget-root="true"
          className="w-full rounded-3xl border border-[#0e2758]/10 bg-[rgba(255,253,244,0.98)] p-3 shadow-[0_22px_50px_rgba(14,39,88,0.22)] backdrop-blur [&_h2]:m-0 [&_p]:m-0"
        >
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0 flex-1">
              <div className="flex min-w-0 items-center gap-1">
                <span className="group relative min-w-0 flex-1">
                  <h2
                    className="min-w-0 truncate text-lg font-bold text-[#0e2758]"
                    style={{ fontFamily: "'Merriweather Sans', sans-serif" }}
                  >
                    {page?.session.name ?? sessionId}
                  </h2>
                  <span className="pointer-events-none absolute bottom-[calc(100%+8px)] left-0 z-10 max-w-[min(420px,calc(100vw-32px))] rounded-lg bg-[#0e2758] px-2 py-1 text-xs font-medium text-white opacity-0 shadow-lg transition duration-150 group-hover:opacity-100">
                    {page?.session.name ?? sessionId}
                  </span>
                </span>
                {canManageSession ? (
                  <TooltipIconButton
                    ariaLabel="Rename"
                    className={titleActionButtonClassName}
                    onClick={() => void renameSession()}
                    tooltip="Rename"
                  >
                    <IconFrame>
                      <RenameIcon />
                    </IconFrame>
                  </TooltipIconButton>
                ) : null}
                <TooltipIconButton
                  ariaLabel="Fork"
                  className={titleActionButtonClassName}
                  disabled={isForkingSession}
                  onClick={() => void forkSession()}
                  tooltip="Fork"
                >
                  <IconFrame>
                    <ForkIcon />
                  </IconFrame>
                </TooltipIconButton>
                <div ref={shareMenuRef} className="group relative inline-flex">
                  <button
                    type="button"
                    aria-label="Share"
                    disabled={shareAction !== null}
                    className={titleActionButtonClassName}
                    onClick={() =>
                      setShareMenuOpen((current) => {
                        const next = !current;
                        if (!next) {
                          setShowShareMenuTooltips(false);
                        }
                        return next;
                      })
                    }
                  >
                    <IconFrame>
                      <ShareIcon />
                    </IconFrame>
                  </button>
                  {!shareMenuOpen ? (
                    <span className="pointer-events-none absolute bottom-[calc(100%+8px)] left-1/2 z-10 min-w-max -translate-x-1/2 rounded-lg bg-[#0e2758] px-2 py-1 text-xs font-medium text-white opacity-0 shadow-lg transition duration-150 group-hover:opacity-100">
                      Share
                    </span>
                  ) : null}
                  {shareMenuOpen ? (
                    <div
                      className="absolute bottom-[calc(100%+10px)] left-1/2 z-20 flex w-[220px] -translate-x-1/2 flex-col gap-1 rounded-2xl border border-[#0e2758]/12 bg-white p-1.5 shadow-[0_22px_50px_rgba(14,39,88,0.16)]"
                      onPointerEnter={() => setShowShareMenuTooltips(true)}
                      onPointerLeave={() => setShowShareMenuTooltips(false)}
                    >
                      <TooltipMenuButton
                        onClick={() => void copyShareLink()}
                        disabled={shareAction !== null}
                        showTooltip={showShareMenuTooltips}
                        tooltip="This is useful to send to another human for feedback on this page."
                      >
                        Copy link to this feedback session
                      </TooltipMenuButton>
                      <TooltipMenuButton
                        onClick={() => void copyAllMarks()}
                        disabled={shareAction !== null || page === null}
                        showTooltip={showShareMenuTooltips}
                        tooltip="This is useful to paste into your coding agent."
                      >
                        Copy all marks to clipboard
                      </TooltipMenuButton>
                    </div>
                  ) : null}
                </div>
              </div>
            </div>
            <div className="flex shrink-0 items-center gap-2 self-start">
              {canAnnotateSession ? (
                <>
                  <TooltipIconButton
                    ariaLabel={
                      mode === "comment"
                        ? "Stop commenting"
                        : "Pick element to comment"
                    }
                    className={`${panelButtonClassName} ${
                      mode === "comment"
                        ? "!border-[#9a6c00] !bg-[#f3ca44] !text-[#5d4300] shadow-sm"
                        : ""
                    }`}
                    onClick={() => toggleMode("comment")}
                    tooltip={
                      mode === "comment"
                        ? "Stop commenting"
                        : "Pick element to comment"
                    }
                  >
                    <IconFrame>
                      <CommentIcon />
                    </IconFrame>
                  </TooltipIconButton>
                  <TooltipIconButton
                    ariaLabel={
                      mode === "text-comment"
                        ? "Stop text commenting"
                        : "Select text to comment"
                    }
                    className={`${panelButtonClassName} ${
                      mode === "text-comment"
                        ? "!border-[#9a6c00] !bg-[#f3ca44] !text-[#5d4300] shadow-sm"
                        : ""
                    }`}
                    onClick={() => toggleMode("text-comment")}
                    tooltip={
                      mode === "text-comment"
                        ? "Stop text commenting"
                        : "Select text to comment"
                    }
                  >
                    <IconFrame>
                      <TextCommentIcon />
                    </IconFrame>
                  </TooltipIconButton>
                  <TooltipIconButton
                    ariaLabel={
                      mode === "text-edit" ? "Stop editing" : "Edit text"
                    }
                    className={`${panelButtonClassName} ${
                      mode === "text-edit"
                        ? "!border-[#9a6c00] !bg-[#f3ca44] !text-[#5d4300] shadow-sm"
                        : ""
                    }`}
                    onClick={() => toggleMode("text-edit")}
                    tooltip={
                      mode === "text-edit" ? "Stop editing" : "Edit text"
                    }
                  >
                    <IconFrame>
                      <TextEditIcon />
                    </IconFrame>
                  </TooltipIconButton>
                </>
              ) : null}
              <TooltipIconButton
                ariaLabel="Close feedback session"
                className={`${titleActionButtonClassName} ml-1`}
                onClick={onClose}
                tooltip="Close feedback session"
              >
                <IconFrame>
                  <CloseIcon />
                </IconFrame>
              </TooltipIconButton>
            </div>
          </div>

          {mode === "comment" ? (
            <p className="mt-2 rounded-xl bg-[#fff6d5] px-3 py-2 text-xs text-[#5d4300]">
              Comment mode on. Hover to preview, then click the element you want
              to annotate. Press Esc to cancel.
            </p>
          ) : null}

          {mode === "text-edit" ? (
            <p className="mt-2 rounded-xl bg-[#fff6d5] px-3 py-2 text-xs text-[#5d4300]">
              Edit mode on. Hover text to preview, then click to edit it. Press
              Esc to cancel.
            </p>
          ) : null}

          {mode === "text-comment" ? (
            <p className="mt-2 rounded-xl bg-[#fff6d5] px-3 py-2 text-xs text-[#5d4300]">
              Text comment mode on. Select text within a single block, then
              release to attach a comment. Press Esc to cancel.
            </p>
          ) : null}

          {guidanceMessage ? (
            <p className="mt-2 rounded-xl bg-[#fff6d5] px-3 py-2 text-xs text-[#5d4300]">
              {guidanceMessage}
            </p>
          ) : null}

          {statusMessage ? (
            <p className="mt-2 rounded-xl bg-[#f2ebd7] px-3 py-2 text-xs text-[#0e2758]">
              {statusMessage}
            </p>
          ) : null}

          {isLoading ? (
            <p className="text-sm text-[#4a5f8c]">Loading…</p>
          ) : null}

          {errorMessage ? (
            <p className="mt-2 rounded-xl bg-[#fff3ec] px-3 py-2 text-sm text-[#b25c3b]">
              {errorMessage}
            </p>
          ) : null}
        </div>
      </div>
    </>
  );
}
