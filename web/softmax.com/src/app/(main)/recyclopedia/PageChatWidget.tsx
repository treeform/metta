"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import posthog from "posthog-js";
import { useThumbSurvey } from "posthog-js/react/surveys";

import styles from "./recyclopedia.module.css";

type ChatVariant = "general" | "rheomode";

type ChatWidgetConfig = {
  endpoint: string;
  buttonImageSrc: string;
  buttonClassName?: string;
  panelClassName?: string;
  title: string;
  subtitle: string;
  initialMessage: string;
  inputPlaceholder: string;
  inputPlaceholderWithSelection?: string;
  submitLabel: string;
  loadingLabel: string;
};

const CHAT_WIDGET_CONFIG: Record<ChatVariant, ChatWidgetConfig> = {
  general: {
    endpoint: "/api/recyclopedia/explainer",
    buttonImageSrc: "/cogames/roles/cog.png",
    panelClassName: styles.chatPanelPrimary,
    title: "Explainer",
    subtitle: "reading this page",
    initialMessage:
      "Ask me about the page you’re reading, or about your current text selection. I’ll answer from the Recyclopedia context I was given.",
    inputPlaceholder: "Ask about this page...",
    inputPlaceholderWithSelection: "Ask about this selection...",
    submitLabel: "Ask",
    loadingLabel: "thinking...",
  },
  rheomode: {
    endpoint: "/api/recyclopedia/rheomoder",
    buttonImageSrc: "/cogames/roles/aligner.png",
    buttonClassName: styles.chatCogButtonSecondary,
    panelClassName: styles.chatPanelSecondary,
    title: "Rheomoder",
    subtitle: "flowing this page",
    initialMessage:
      "I can rheomode this page, or your current text selection, into a more flowing/process-oriented register.",
    inputPlaceholder: "Convert this page to rheomode...",
    inputPlaceholderWithSelection: "Convert this selection to rheomode...",
    submitLabel: "Flow",
    loadingLabel: "rephrasing...",
  },
};

type ChatMessage = {
  role: "user" | "assistant";
  content: string;
  traceId?: string;
};

type HighlightRect = {
  top: number;
  left: number;
  width: number;
  height: number;
};

type ChatState = {
  messages: ChatMessage[];
  question: string;
  error: string | null;
  isLoading: boolean;
};

const AI_SESSION_STORAGE_KEY_PREFIX = "softmax.llm.aiSessionId";
const RECYCLOPEDIA_LLM_FEEDBACK_SURVEY_ID =
  "019d4139-0bb1-0000-be4b-b76a6b8b0c8a";

function createId() {
  return crypto.randomUUID();
}

function readAnalyticsDistinctId() {
  return posthog.get_distinct_id() || null;
}

function getAiSessionStorageKey(variant: ChatVariant) {
  return `${AI_SESSION_STORAGE_KEY_PREFIX}.${variant}`;
}

function readAiSessionId(variant: ChatVariant) {
  const existingSessionId = window.sessionStorage.getItem(
    getAiSessionStorageKey(variant),
  );
  if (existingSessionId) {
    return existingSessionId;
  }

  const sessionId = createId();
  window.sessionStorage.setItem(getAiSessionStorageKey(variant), sessionId);
  return sessionId;
}

function readSelectionText(): string | null {
  if (typeof window === "undefined") {
    return null;
  }

  const selection = window.getSelection();
  const text = selection?.toString().trim() || "";
  return text.length > 0 ? text : null;
}

function selectionIsInsideContentRoot(contentRootId: string): boolean {
  if (typeof window === "undefined") {
    return false;
  }

  const selection = window.getSelection();
  if (!selection || selection.rangeCount === 0) {
    return false;
  }

  const anchorNode = selection.anchorNode;
  if (!anchorNode) {
    return false;
  }

  const root = document.getElementById(contentRootId);
  return Boolean(root && root.contains(anchorNode));
}

function readSelectionRange(): Range | null {
  if (typeof window === "undefined") {
    return null;
  }

  const selection = window.getSelection();
  if (!selection || selection.rangeCount === 0 || selection.isCollapsed) {
    return null;
  }

  return selection.getRangeAt(0).cloneRange();
}

function rangeToHighlightRects(range: Range | null): HighlightRect[] {
  if (!range) {
    return [];
  }

  return Array.from(range.getClientRects())
    .filter((rect) => rect.width > 0 && rect.height > 0)
    .map((rect) => ({
      top: rect.top,
      left: rect.left,
      width: rect.width,
      height: rect.height,
    }));
}

function selectionIsInsideWidget(widgetRoot: HTMLElement | null): boolean {
  if (typeof window === "undefined" || !widgetRoot) {
    return false;
  }

  const selection = window.getSelection();
  if (!selection || selection.rangeCount === 0) {
    return false;
  }

  const anchorNode = selection.anchorNode;
  return Boolean(anchorNode && widgetRoot.contains(anchorNode));
}

function activeElementIsInsideWidget(widgetRoot: HTMLElement | null): boolean {
  if (typeof document === "undefined" || !widgetRoot) {
    return false;
  }

  const activeElement = document.activeElement;
  return Boolean(activeElement && widgetRoot.contains(activeElement));
}

function buildInitialChatStates(): Record<ChatVariant, ChatState> {
  return {
    general: {
      messages: [
        {
          role: "assistant",
          content: CHAT_WIDGET_CONFIG.general.initialMessage,
        },
      ],
      question: "",
      error: null,
      isLoading: false,
    },
    rheomode: {
      messages: [
        {
          role: "assistant",
          content: CHAT_WIDGET_CONFIG.rheomode.initialMessage,
        },
      ],
      question: "",
      error: null,
      isLoading: false,
    },
  };
}

function LlmTurnFeedback({
  traceId,
  chatbotName,
}: {
  traceId: string;
  chatbotName: "explainer" | "rheomoder";
}) {
  const { respond, response, triggerRef } = useThumbSurvey({
    surveyId: RECYCLOPEDIA_LLM_FEEDBACK_SURVEY_ID,
    properties: {
      $ai_trace_id: traceId,
      feature: "recyclopedia",
      chatbot_name: chatbotName,
    },
  });

  return (
    <div ref={triggerRef} className={styles.chatFeedback}>
      <span className={styles.chatFeedbackLabel}>helpful?</span>
      <button
        type="button"
        className={
          response === "up"
            ? `${styles.chatFeedbackButton} ${styles.chatFeedbackButtonActive}`
            : styles.chatFeedbackButton
        }
        onClick={() => respond("up")}
        aria-label="Mark response helpful"
      >
        👍
      </button>
      <button
        type="button"
        className={
          response === "down"
            ? `${styles.chatFeedbackButton} ${styles.chatFeedbackButtonActive}`
            : styles.chatFeedbackButton
        }
        onClick={() => respond("down")}
        aria-label="Mark response unhelpful"
      >
        👎
      </button>
    </div>
  );
}

export function PageChatWidget({
  pageTitle,
  pageContext,
}: {
  pageTitle: string;
  pageContext: string;
}) {
  const [activeVariant, setActiveVariant] = useState<ChatVariant | null>(null);
  const [selectionText, setSelectionText] = useState<string | null>(null);
  const [highlightRects, setHighlightRects] = useState<HighlightRect[]>([]);
  const [chatStates, setChatStates] = useState<Record<ChatVariant, ChatState>>(
    buildInitialChatStates,
  );
  const [analyticsDistinctId, setAnalyticsDistinctId] = useState<string | null>(
    null,
  );
  const [aiSessionIds, setAiSessionIds] = useState<
    Partial<Record<ChatVariant, string>>
  >({});
  const widgetRootRef = useRef<HTMLDivElement>(null);
  const messageListRef = useRef<HTMLDivElement>(null);
  const storedRangeRef = useRef<Range | null>(null);

  const activeConfig = activeVariant ? CHAT_WIDGET_CONFIG[activeVariant] : null;
  const activeChatbotName =
    activeVariant === "general"
      ? "explainer"
      : activeVariant === "rheomode"
        ? "rheomoder"
        : null;
  const activeState = activeVariant ? chatStates[activeVariant] : null;
  const activeQuestion = activeState?.question ?? "";

  function clearStoredSelection() {
    setSelectionText(null);
    storedRangeRef.current = null;
    setHighlightRects([]);
  }

  function preserveCurrentSelection() {
    if (!selectionIsInsideContentRoot("recyclopedia-page-content")) {
      return;
    }

    const nextSelection = readSelectionText();
    if (nextSelection) {
      setSelectionText(nextSelection);
      storedRangeRef.current = readSelectionRange();
      setHighlightRects(rangeToHighlightRects(storedRangeRef.current));
    }
  }

  function updateChatState(
    variant: ChatVariant,
    updater: (current: ChatState) => ChatState,
  ) {
    setChatStates((current) => ({
      ...current,
      [variant]: updater(current[variant]),
    }));
  }

  useEffect(() => {
    setAnalyticsDistinctId(readAnalyticsDistinctId());
    setAiSessionIds({
      general: readAiSessionId("general"),
      rheomode: readAiSessionId("rheomode"),
    });
  }, []);

  useEffect(() => {
    function refreshStoredHighlight() {
      if (!storedRangeRef.current) {
        return;
      }

      setHighlightRects(rangeToHighlightRects(storedRangeRef.current));
    }

    function syncSelection() {
      const widgetRoot = widgetRootRef.current;
      if (!selectionIsInsideContentRoot("recyclopedia-page-content")) {
        if (
          activeElementIsInsideWidget(widgetRoot) ||
          selectionIsInsideWidget(widgetRoot)
        ) {
          return;
        }

        clearStoredSelection();
        return;
      }

      const nextSelection = readSelectionText();
      if (nextSelection) {
        setSelectionText(nextSelection);
        storedRangeRef.current = readSelectionRange();
        setHighlightRects(rangeToHighlightRects(storedRangeRef.current));
        return;
      }

      clearStoredSelection();
    }

    document.addEventListener("selectionchange", syncSelection);
    window.addEventListener("mouseup", syncSelection);
    window.addEventListener("keyup", syncSelection);
    window.addEventListener("scroll", refreshStoredHighlight, true);
    window.addEventListener("resize", refreshStoredHighlight);
    return () => {
      document.removeEventListener("selectionchange", syncSelection);
      window.removeEventListener("mouseup", syncSelection);
      window.removeEventListener("keyup", syncSelection);
      window.removeEventListener("scroll", refreshStoredHighlight, true);
      window.removeEventListener("resize", refreshStoredHighlight);
    };
  }, []);

  useEffect(() => {
    if (!activeVariant) {
      return;
    }

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setActiveVariant(null);
      }
    }

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [activeVariant]);

  useEffect(() => {
    const list = messageListRef.current;
    if (list) {
      list.scrollTop = list.scrollHeight;
    }
  }, [activeVariant, chatStates]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!activeVariant || !activeState) {
      return;
    }

    const trimmedQuestion = activeState.question.trim();
    if (!trimmedQuestion || activeState.isLoading) {
      return;
    }

    const currentVariant = activeVariant;
    const currentConfig = CHAT_WIDGET_CONFIG[currentVariant];
    const messageHistory = activeState.messages.slice(1);
    const distinctId = analyticsDistinctId ?? readAnalyticsDistinctId();
    const sessionId =
      aiSessionIds[currentVariant] ?? readAiSessionId(currentVariant);
    const traceId = createId();

    if (!analyticsDistinctId) {
      setAnalyticsDistinctId(distinctId);
    }
    if (!aiSessionIds[currentVariant]) {
      setAiSessionIds((current) => ({
        ...current,
        [currentVariant]: sessionId,
      }));
    }

    updateChatState(currentVariant, (current) => ({
      ...current,
      messages: [
        ...current.messages,
        { role: "user", content: trimmedQuestion },
      ],
      question: "",
      error: null,
      isLoading: true,
    }));

    try {
      const response = await fetch(currentConfig.endpoint, {
        method: "POST",
        headers: {
          "content-type": "application/json",
        },
        body: JSON.stringify({
          messages: messageHistory,
          pageTitle,
          pageContext,
          selectionText: selectionText ?? undefined,
          question: trimmedQuestion,
          analytics: {
            distinctId,
            sessionId,
            traceId,
            pagePath: window.location.pathname,
          },
        }),
      });

      const data = (await response.json()) as {
        answer?: string;
        error?: string;
      };
      if (!response.ok || !data.answer) {
        throw new Error(data.error || "Failed to get response");
      }

      updateChatState(currentVariant, (current) => ({
        ...current,
        messages: [
          ...current.messages,
          { role: "assistant", content: data.answer!, traceId },
        ],
        isLoading: false,
      }));
    } catch (submitError) {
      updateChatState(currentVariant, (current) => ({
        ...current,
        error:
          submitError instanceof Error ? submitError.message : "Request failed",
        isLoading: false,
      }));
    }
  }

  return (
    <div ref={widgetRootRef}>
      {highlightRects.map((rect, index) => (
        <span
          key={`page-chat-highlight-${index}`}
          className={styles.selectionHighlight}
          style={{
            top: rect.top,
            left: rect.left,
            width: rect.width,
            height: rect.height,
          }}
          aria-hidden="true"
        />
      ))}

      <div className={styles.chatDock}>
        {(
          Object.entries(CHAT_WIDGET_CONFIG) as [
            ChatVariant,
            (typeof CHAT_WIDGET_CONFIG)[ChatVariant],
          ][]
        ).map(([variant, config]) => (
          <button
            key={variant}
            type="button"
            className={
              config.buttonClassName
                ? `${styles.chatCogButton} ${config.buttonClassName}`
                : styles.chatCogButton
            }
            onMouseDownCapture={preserveCurrentSelection}
            onClick={() =>
              setActiveVariant((current) =>
                current === variant ? null : variant,
              )
            }
            aria-expanded={activeVariant === variant}
            aria-controls="recyclopedia-page-chat-panel"
            aria-label={
              activeVariant === variant
                ? `Close ${config.title} chat`
                : `Open ${config.title} chat`
            }
          >
            <img
              src={config.buttonImageSrc}
              alt=""
              aria-hidden="true"
              className={styles.chatCogIcon}
            />
            <span className={styles.chatCogGlow} aria-hidden="true" />
            <span className={styles.chatCogTooltip} aria-hidden="true">
              {config.title}
            </span>
          </button>
        ))}
      </div>

      {activeConfig && activeState && (
        <section
          id="recyclopedia-page-chat-panel"
          className={`${styles.chatPanel} ${activeConfig.panelClassName ?? ""}`.trim()}
          onMouseDownCapture={preserveCurrentSelection}
          aria-label={`${activeConfig.title} chat`}
        >
          <div className={styles.chatPanelHeader}>
            <div>
              <div className={styles.chatPanelTitle}>{activeConfig.title}</div>
              <div className={styles.chatPanelSubtitle}>
                {activeConfig.subtitle}
              </div>
            </div>
            <button
              type="button"
              className={styles.chatCloseButton}
              onClick={() => setActiveVariant(null)}
              aria-label={`Close ${activeConfig.title} chat`}
            >
              ×
            </button>
          </div>

          {selectionText && (
            <div className={styles.selectionPill}>
              selection active:{" "}
              {selectionText.length > 90
                ? `${selectionText.slice(0, 90)}...`
                : selectionText}
            </div>
          )}

          <div className={styles.chatMessages} ref={messageListRef}>
            {activeState.messages.map((message, index) => (
              <div key={message.traceId ?? `${message.role}-${index}`}>
                <div
                  className={
                    message.role === "assistant"
                      ? styles.chatBubbleAssistant
                      : styles.chatBubbleUser
                  }
                >
                  {message.content}
                </div>
                {message.role === "assistant" && message.traceId ? (
                  <LlmTurnFeedback
                    traceId={message.traceId}
                    chatbotName={activeChatbotName!}
                  />
                ) : null}
              </div>
            ))}
            {activeState.isLoading && (
              <div className={styles.chatBubbleAssistant}>
                {activeConfig.loadingLabel}
              </div>
            )}
          </div>

          {activeState.error && (
            <p className={styles.chatError}>{activeState.error}</p>
          )}

          <form className={styles.chatForm} onSubmit={handleSubmit}>
            <textarea
              value={activeQuestion}
              onChange={(event) =>
                updateChatState(activeVariant as ChatVariant, (current) => ({
                  ...current,
                  question: event.target.value,
                }))
              }
              className={styles.chatInput}
              rows={3}
              placeholder={
                selectionText && activeConfig.inputPlaceholderWithSelection
                  ? activeConfig.inputPlaceholderWithSelection
                  : activeConfig.inputPlaceholder
              }
            />
            <button
              type="submit"
              className={styles.chatSendButton}
              disabled={activeState.isLoading || !activeQuestion.trim()}
            >
              {activeConfig.submitLabel}
            </button>
          </form>
        </section>
      )}
    </div>
  );
}
