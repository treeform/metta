"use client";

import clsx from "clsx";
import { toPng } from "html-to-image";
import { use, useCallback, useEffect, useRef, useState } from "react";
import Markdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

import type { PostEntryPublic, PostPublic } from "@observatory/lib/api";
import { formatRelativeTime as _formatRelativeTime } from "@observatory/utils/datetime";

function formatRelativeTime(value: string | null): string {
  return _formatRelativeTime(value).replace(/ ago$/, "");
}

import { AppContext } from "@observatory-app/AppContext";

import { usePostFeed } from "../hooks/usePosts";
import { useSocialInteractions } from "../hooks/useSocialInteractions";
import { useV2Explorer } from "../V2ExplorerContext";
import {
  avatarBackgroundForName,
  avatarImageForName,
  PlayerAvatar,
} from "./PlayerAvatar";
import { Skeleton } from "./primitives";

function CompositeAvatar({
  playerName,
  playerAvatarUrl,
  userName,
  userAvatarUrl,
  userGlyph,
  size = 40,
  highlightPlayer,
  highlightUser,
  onPlayerHover,
  onUserHover,
  onPlayerClick,
  onUserClick,
}: {
  playerName: string;
  playerAvatarUrl?: string | null;
  userName?: string;
  userAvatarUrl?: string | null;
  userGlyph?: string;
  size?: number;
  highlightPlayer?: boolean;
  highlightUser?: boolean;
  onPlayerHover?: (hovering: boolean) => void;
  onUserHover?: (hovering: boolean) => void;
  onPlayerClick?: () => void;
  onUserClick?: () => void;
}) {
  const userSize = Math.round(size * 0.65);
  const userSrc = userAvatarUrl ?? avatarImageForName(userName ?? "?");
  const userBg = avatarBackgroundForName(userName ?? "?");
  const peekOffset = Math.round(userSize * 0.45);
  return (
    <div
      style={{
        position: "relative",
        width: size + peekOffset,
        height: size + peekOffset,
        flexShrink: 0,
      }}
    >
      <div
        style={{
          position: "absolute",
          top: 0,
          left: 0,
          width: userSize,
          height: userSize,
          borderRadius: "50%",
          background: userBg,
          border: highlightUser
            ? "2.5px solid var(--ink-gold)"
            : "2.5px solid var(--surface)",
          overflow: "hidden",
          transition: "border-color 0.15s",
          zIndex: 0,
          cursor: onUserClick ? "pointer" : undefined,
        }}
        onMouseEnter={() => onUserHover?.(true)}
        onMouseLeave={() => onUserHover?.(false)}
        onClick={(e) => {
          if (onUserClick) {
            e.stopPropagation();
            onUserClick();
          }
        }}
      >
        {userGlyph ? (
          <span
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              width: "100%",
              height: "100%",
              fontSize: userSize * 0.75,
              fontWeight: 400,
              color: "var(--fg)",
            }}
          >
            {userGlyph}
          </span>
        ) : (
          <img
            src={userSrc}
            alt={userName ?? ""}
            style={{ width: "100%", height: "100%", objectFit: "cover" }}
          />
        )}
      </div>
      <div
        style={{
          position: "absolute",
          bottom: 0,
          right: 0,
          width: size,
          height: size,
          borderRadius: "50%",
          border: highlightPlayer
            ? "3px solid var(--ink-gold)"
            : "3px solid var(--surface)",
          transition: "border-color 0.15s",
          zIndex: 1,
          cursor: onPlayerClick ? "pointer" : undefined,
        }}
        onMouseEnter={() => onPlayerHover?.(true)}
        onMouseLeave={() => onPlayerHover?.(false)}
        onClick={(e) => {
          if (onPlayerClick) {
            e.stopPropagation();
            onPlayerClick();
          }
        }}
      >
        <PlayerAvatar
          name={playerName}
          size={size - 5}
          imageUrl={playerAvatarUrl}
        />
      </div>
    </div>
  );
}

function IconComment({ active }: { active?: boolean }) {
  return (
    <svg
      width="22"
      height="22"
      viewBox="0 0 24 24"
      fill={active ? "currentColor" : "none"}
      stroke="currentColor"
      strokeWidth="2"
    >
      <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
    </svg>
  );
}

function IconShare() {
  return (
    <svg
      width="22"
      height="22"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
    >
      <path d="M4 12v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8" />
      <polyline points="16 6 12 2 8 6" />
      <line x1="12" y1="2" x2="12" y2="15" />
    </svg>
  );
}

function IconX() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor">
      <path d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z" />
    </svg>
  );
}

function IconFacebook() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor">
      <path d="M24 12.073c0-6.627-5.373-12-12-12s-12 5.373-12 12c0 5.99 4.388 10.954 10.125 11.854v-8.385H7.078v-3.47h3.047V9.43c0-3.007 1.792-4.669 4.533-4.669 1.312 0 2.686.235 2.686.235v2.953H15.83c-1.491 0-1.956.925-1.956 1.874v2.25h3.328l-.532 3.47h-2.796v8.385C19.612 23.027 24 18.062 24 12.073z" />
    </svg>
  );
}

function IconDownload() {
  return (
    <svg
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
    >
      <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
      <polyline points="7 10 12 15 17 10" />
      <line x1="12" y1="15" x2="12" y2="3" />
    </svg>
  );
}

function IconCopy() {
  return (
    <svg
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
    >
      <rect x="9" y="9" width="13" height="13" rx="2" ry="2" />
      <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
    </svg>
  );
}

function SharePopover({
  cardRef,
  onClose,
}: {
  cardRef: React.RefObject<HTMLElement | null>;
  onClose: () => void;
}) {
  const rootRef = useRef<HTMLDivElement | null>(null);
  const [status, setStatus] = useState<
    "idle" | "copying" | "copied" | "downloading"
  >("idle");

  useEffect(() => {
    const onDocClick = (event: globalThis.MouseEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) onClose();
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, [onClose]);

  const captureCard = useCallback(async () => {
    if (!cardRef.current) return null;
    onClose();
    await new Promise((r) =>
      requestAnimationFrame(() => requestAnimationFrame(r)),
    );
    return toPng(cardRef.current, {
      pixelRatio: 2,
      skipFonts: true,
      filter: (node) =>
        !(node instanceof HTMLElement && node.dataset.shareExclude === "true"),
    });
  }, [cardRef, onClose]);

  const copyImage = async () => {
    setStatus("copying");
    try {
      const dataUrl = await captureCard();
      if (!dataUrl) {
        setStatus("idle");
        return;
      }
      const res = await fetch(dataUrl);
      const blob = await res.blob();
      await navigator.clipboard.write([
        new ClipboardItem({ "image/png": blob }),
      ]);
      setStatus("copied");
      setTimeout(() => setStatus("idle"), 2000);
    } catch {
      setStatus("idle");
    }
  };

  const downloadImage = async () => {
    setStatus("downloading");
    const dataUrl = await captureCard();
    if (!dataUrl) {
      setStatus("idle");
      return;
    }
    const a = document.createElement("a");
    a.href = dataUrl;
    a.download = "softmax-post.png";
    a.click();
    setStatus("idle");
  };

  const postUrl =
    typeof window !== "undefined"
      ? `${window.location.origin}/observatory/v2`
      : "";

  const shareOptions = [
    {
      label: status === "copied" ? "Copied!" : "Copy image",
      icon: <IconCopy />,
      onClick: () => void copyImage(),
      disabled: status === "copying",
    },
    {
      label: "Download image",
      icon: <IconDownload />,
      onClick: () => void downloadImage(),
      disabled: status === "downloading",
    },
    {
      label: "Share on X",
      icon: <IconX />,
      onClick: () => {
        window.open(
          `https://x.com/intent/tweet?url=${encodeURIComponent(postUrl)}&text=${encodeURIComponent("Check out the latest standings on Softmax Observatory")}`,
          "_blank",
          "noopener",
        );
        onClose();
      },
      disabled: false,
    },
    {
      label: "Share on Facebook",
      icon: <IconFacebook />,
      onClick: () => {
        window.open(
          `https://www.facebook.com/sharer/sharer.php?u=${encodeURIComponent(postUrl)}`,
          "_blank",
          "noopener",
        );
        onClose();
      },
      disabled: false,
    },
  ];

  return (
    <div
      ref={rootRef}
      onClick={(e) => e.stopPropagation()}
      style={{
        position: "absolute",
        bottom: "calc(100% + 6px)",
        right: 0,
        zIndex: 30,
        minWidth: 180,
        padding: 4,
        borderRadius: 8,
        border: "1px solid var(--border)",
        background: "var(--surface)",
        boxShadow: "0 4px 16px rgba(0,0,0,0.10)",
      }}
    >
      {shareOptions.map((opt) => (
        <button
          key={opt.label}
          type="button"
          disabled={opt.disabled}
          onClick={opt.onClick}
          style={{
            all: "unset",
            display: "flex",
            alignItems: "center",
            gap: 8,
            width: "100%",
            padding: "8px 12px",
            fontSize: 13,
            color: "var(--fg)",
            cursor: opt.disabled ? "wait" : "pointer",
            borderRadius: 6,
            boxSizing: "border-box",
            opacity: opt.disabled ? 0.6 : 1,
          }}
          className="hover:bg-[var(--accent-soft)] focus-visible:bg-[var(--accent-soft)] focus-visible:outline-none"
        >
          <span style={{ flexShrink: 0, color: "var(--fg-muted)" }}>
            {opt.icon}
          </span>
          {opt.label}
        </button>
      ))}
    </div>
  );
}

function ShareButton({
  cardRef,
}: {
  cardRef: React.RefObject<HTMLElement | null>;
}) {
  const [open, setOpen] = useState(false);
  return (
    <div style={{ position: "relative" }}>
      <button
        type="button"
        onClick={(e) => {
          e.stopPropagation();
          setOpen((v) => !v);
        }}
        className={clsx(
          "inline-flex items-center gap-1 rounded-full transition-colors",
          "text-[var(--ink)] opacity-90 hover:bg-[var(--accent-soft)] hover:opacity-100",
        )}
        style={{
          display: "inline-flex",
          alignItems: "center",
          gap: 4,
          padding: 8,
          background: "none",
          border: "none",
          cursor: "pointer",
          fontSize: 13,
          fontVariantNumeric: "tabular-nums",
        }}
      >
        <IconShare />
        <span style={{ minWidth: 16, visibility: "hidden" }}>0</span>
      </button>
      {open && (
        <SharePopover cardRef={cardRef} onClose={() => setOpen(false)} />
      )}
    </div>
  );
}

function IconHeart({ active }: { active?: boolean }) {
  return (
    <svg
      width="22"
      height="22"
      viewBox="0 0 24 24"
      fill={active ? "currentColor" : "none"}
      stroke="currentColor"
      strokeWidth="2"
    >
      <path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78L12 21.23l8.84-8.84a5.5 5.5 0 0 0 0-7.78z" />
    </svg>
  );
}

function IconBookmark({ active }: { active?: boolean }) {
  return (
    <svg
      width="22"
      height="22"
      viewBox="0 0 24 24"
      fill={active ? "currentColor" : "none"}
      stroke="currentColor"
      strokeWidth="2"
    >
      <path d="M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z" />
    </svg>
  );
}

function IconViews() {
  return (
    <svg
      width="22"
      height="22"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
    >
      <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" />
      <circle cx="12" cy="12" r="3" />
    </svg>
  );
}

function SocialButton({
  icon,
  count,
  active,
  activeColor,
  onClick,
}: {
  icon: React.ReactNode;
  count?: number;
  active?: boolean;
  activeColor?: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={(e) => {
        e.stopPropagation();
        onClick();
      }}
      className={clsx(
        "inline-flex items-center gap-1 rounded-full transition-colors",
        active
          ? "hover:opacity-80"
          : "text-[var(--ink)] opacity-90 hover:bg-[var(--accent-soft)] hover:opacity-100",
      )}
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: 4,
        padding: 8,
        background: "none",
        border: "none",
        cursor: "pointer",
        fontSize: 13,
        color: active ? activeColor : undefined,
        fontVariantNumeric: "tabular-nums",
      }}
    >
      {icon}
      <span
        style={{
          minWidth: 16,
          visibility: count != null && count > 0 ? "visible" : "hidden",
        }}
      >
        {count ?? 0}
      </span>
    </button>
  );
}

const commentMarkdownComponents: Components = {
  p: ({ children }) => (
    <p className="mb-1 leading-snug last:mb-0">{children}</p>
  ),
  ul: ({ children }) => <ul className="my-1 ml-5 list-disc">{children}</ul>,
  ol: ({ children }) => <ol className="my-1 ml-5 list-decimal">{children}</ol>,
  li: ({ children }) => <li className="my-0.5 pl-0.5">{children}</li>,
  a: ({ children, href }) => (
    <a
      href={href}
      target="_blank"
      rel="noreferrer"
      onClick={(e) => e.stopPropagation()}
      className="underline hover:text-[var(--ink)] focus-visible:ring-2 focus-visible:ring-[var(--accent-strong)] focus-visible:outline-none"
    >
      {children}
    </a>
  ),
  code: ({ children, className }) => (
    <code
      className={className}
      style={{
        borderRadius: 4,
        background: "color-mix(in srgb, var(--ink) 8%, transparent)",
        padding: "1px 4px",
        fontSize: "0.92em",
      }}
    >
      {children}
    </code>
  ),
};

function CommentBody({ body }: { body: string }) {
  return (
    <div style={{ color: "var(--fg)", overflowWrap: "anywhere" }}>
      <Markdown
        remarkPlugins={[remarkGfm]}
        components={commentMarkdownComponents}
      >
        {body}
      </Markdown>
    </div>
  );
}

function CommentInput({
  placeholder,
  playerName,
  onSubmit,
}: {
  placeholder: string;
  playerName: string;
  onSubmit: (body: string) => void;
}) {
  const [draft, setDraft] = useState("");
  const submitDraft = () => {
    const body = draft.trim();
    if (!body) return;
    onSubmit(body);
    setDraft("");
  };

  return (
    <div
      style={{
        display: "flex",
        gap: 10,
        marginTop: 8,
        alignItems: "flex-start",
      }}
    >
      <PlayerAvatar name={playerName} size={32} />
      <textarea
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={(e) => {
          if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && draft.trim()) {
            e.preventDefault();
            submitDraft();
          }
        }}
        placeholder={placeholder}
        onClick={(e) => e.stopPropagation()}
        rows={3}
        maxLength={2000}
        style={{
          flex: 1,
          minHeight: 72,
          padding: "8px 10px",
          fontSize: 13,
          lineHeight: 1.4,
          border: "1px solid var(--border)",
          borderRadius: 6,
          background: "var(--bg)",
          color: "var(--fg)",
          outline: "none",
          resize: "vertical",
        }}
        className="focus-visible:border-[var(--accent-strong)] focus-visible:ring-2 focus-visible:ring-[var(--accent-strong)]"
      />
      <button
        type="button"
        disabled={!draft.trim()}
        onClick={(e) => {
          e.stopPropagation();
          submitDraft();
        }}
        style={{
          padding: "6px 14px",
          fontSize: 13,
          fontWeight: 600,
          borderRadius: 6,
          border: "none",
          background: "var(--ink)",
          color: "#fff",
          cursor: draft.trim() ? "pointer" : "not-allowed",
          opacity: draft.trim() ? 1 : 0.5,
        }}
      >
        Post
      </button>
    </div>
  );
}

function ReplyItem({
  reply,
  isOwn,
  onReply,
  onDelete,
}: {
  reply: {
    id: string;
    author_id: string;
    author_name: string;
    body: string;
    created_at: string;
  };
  isOwn: boolean;
  onReply: () => void;
  onDelete: (commentId: string) => void;
}) {
  const isDeleted = reply.author_id === "";
  return (
    <div style={{ padding: "4px 0" }}>
      {isDeleted ? (
        <div
          style={{
            fontSize: 13,
            fontStyle: "italic",
            color: "var(--fg-subtle)",
            paddingLeft: 32,
          }}
        >
          [deleted]
        </div>
      ) : (
        <div
          style={{
            display: "flex",
            gap: 8,
            fontSize: 13,
            alignItems: "flex-start",
          }}
        >
          <PlayerAvatar name={reply.author_name} size={24} />
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{ display: "flex", gap: 6, alignItems: "baseline" }}>
              <span
                style={{
                  fontWeight: 600,
                  color: "var(--fg)",
                  flexShrink: 0,
                }}
              >
                {reply.author_name}
              </span>
              <span
                style={{
                  fontSize: 11,
                  color: "var(--fg-subtle)",
                  flexShrink: 0,
                }}
              >
                {formatRelativeTime(reply.created_at)}
              </span>
            </div>
            <CommentBody body={reply.body} />
            <div style={{ display: "flex", gap: 10, marginTop: 2 }}>
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  onReply();
                }}
                style={{
                  all: "unset",
                  cursor: "pointer",
                  fontSize: 11,
                  color: "var(--fg-subtle)",
                }}
                className="hover:text-[var(--fg-muted)] focus-visible:underline focus-visible:outline-none"
              >
                Reply
              </button>
              {isOwn && (
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    onDelete(reply.id);
                  }}
                  style={{
                    all: "unset",
                    cursor: "pointer",
                    fontSize: 11,
                    color: "var(--fg-subtle)",
                  }}
                  className="hover:text-[var(--err,#dc2626)] focus-visible:underline focus-visible:outline-none"
                >
                  Delete
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function CommentThread({
  comment,
  replies,
  currentPlayerId,
  currentPlayerName,
  onReply,
  onDelete,
}: {
  comment: {
    id: string;
    author_id: string;
    author_name: string;
    body: string;
    created_at: string;
  };
  replies: {
    id: string;
    author_id: string;
    author_name: string;
    body: string;
    created_at: string;
  }[];
  currentPlayerId: string;
  currentPlayerName: string;
  onReply: (body: string, parentId: string) => void;
  onDelete: (commentId: string) => void;
}) {
  const [replyOpen, setReplyOpen] = useState(false);
  const isOwn = comment.author_id === currentPlayerId;
  const isDeleted = comment.author_id === "";
  return (
    <div style={{ padding: "6px 0" }}>
      {isDeleted ? (
        <div
          style={{
            fontSize: 13,
            fontStyle: "italic",
            color: "var(--fg-subtle)",
            paddingLeft: 32,
          }}
        >
          [deleted]
        </div>
      ) : (
        <div
          style={{
            display: "flex",
            gap: 8,
            fontSize: 13,
            alignItems: "flex-start",
          }}
        >
          <PlayerAvatar name={comment.author_name} size={24} />
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{ display: "flex", gap: 6, alignItems: "baseline" }}>
              <span
                style={{ fontWeight: 600, color: "var(--fg)", flexShrink: 0 }}
              >
                {comment.author_name}
              </span>
              <span
                style={{
                  fontSize: 11,
                  color: "var(--fg-subtle)",
                  flexShrink: 0,
                }}
              >
                {formatRelativeTime(comment.created_at)}
              </span>
            </div>
            <CommentBody body={comment.body} />
            <div style={{ display: "flex", gap: 10, marginTop: 2 }}>
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  setReplyOpen((v) => !v);
                }}
                style={{
                  all: "unset",
                  cursor: "pointer",
                  fontSize: 11,
                  color: "var(--fg-subtle)",
                }}
                className="hover:text-[var(--fg-muted)] focus-visible:underline focus-visible:outline-none"
              >
                Reply
              </button>
              {isOwn && (
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    onDelete(comment.id);
                  }}
                  style={{
                    all: "unset",
                    cursor: "pointer",
                    fontSize: 11,
                    color: "var(--fg-subtle)",
                  }}
                  className="hover:text-[var(--err,#dc2626)] focus-visible:underline focus-visible:outline-none"
                >
                  Delete
                </button>
              )}
            </div>
          </div>
        </div>
      )}
      {replies.length > 0 && (
        <div
          style={{
            marginLeft: 20,
            borderLeft: "1px solid var(--border)",
            paddingLeft: 12,
            marginTop: 4,
          }}
        >
          {replies.map((r) => {
            const isOwnReply = r.author_id === currentPlayerId;
            return (
              <ReplyItem
                key={r.id}
                reply={r}
                isOwn={isOwnReply}
                onReply={() => setReplyOpen(true)}
                onDelete={onDelete}
              />
            );
          })}
        </div>
      )}
      {replyOpen && (
        <div style={{ marginLeft: 20, marginTop: 4 }}>
          <CommentInput
            placeholder="Reply…"
            playerName={currentPlayerName}
            onSubmit={(body) => {
              onReply(body, comment.id);
              setReplyOpen(false);
            }}
          />
        </div>
      )}
    </div>
  );
}

function CommentSection({
  comments,
  currentPlayerId,
  currentPlayerName,
  onSubmit,
  onDelete,
}: {
  comments: {
    id: string;
    parent_id: string | null;
    author_id: string;
    author_name: string;
    body: string;
    created_at: string;
  }[];
  currentPlayerId: string;
  currentPlayerName: string;
  onSubmit: (body: string, parentId?: string) => void;
  onDelete: (commentId: string) => void;
}) {
  const topLevel = comments.filter((c) => c.parent_id === null);
  const repliesByParent = new Map<string, typeof comments>();
  for (const c of comments) {
    if (c.parent_id) {
      const arr = repliesByParent.get(c.parent_id) ?? [];
      arr.push(c);
      repliesByParent.set(c.parent_id, arr);
    }
  }

  return (
    <div
      style={{
        marginTop: 8,
        paddingTop: 8,
        borderTop: "1px solid var(--border)",
      }}
      onClick={(e) => e.stopPropagation()}
    >
      {topLevel.map((c) => (
        <CommentThread
          key={c.id}
          comment={c}
          replies={repliesByParent.get(c.id) ?? []}
          currentPlayerId={currentPlayerId}
          currentPlayerName={currentPlayerName}
          onReply={onSubmit}
          onDelete={onDelete}
        />
      ))}
      <CommentInput
        placeholder="Add a comment…"
        playerName={currentPlayerName}
        onSubmit={(body) => onSubmit(body)}
      />
    </div>
  );
}

const lbHeader: React.CSSProperties = {
  display: "flex",
  alignItems: "baseline",
  padding: "0 0 4px",
  gap: 10,
  fontSize: 12,
  fontWeight: 500,
  textTransform: "uppercase" as const,
  letterSpacing: "0.05em",
  color: "color-mix(in srgb, var(--ink) 80%, transparent)",
  borderBottom: "1px solid color-mix(in srgb, var(--ink) 95%, transparent)",
  marginBottom: 2,
};

const lbRow: React.CSSProperties = {
  display: "flex",
  alignItems: "baseline",
  padding: "6px 0",
  gap: 10,
  fontSize: 15,
  fontWeight: 500,
  fontFamily: "var(--font-serif)",
};

const lbRank: React.CSSProperties = {
  width: 26,
  textAlign: "right",
  fontSize: 15,
  color: "color-mix(in srgb, var(--ink-terracotta) 70%, var(--fg))",
  flexShrink: 0,
  fontVariantNumeric: "tabular-nums",
};

const lbName: React.CSSProperties = {
  flex: 1,
  minWidth: 0,
  overflow: "hidden",
  textOverflow: "ellipsis",
  whiteSpace: "nowrap",
  color: "color-mix(in srgb, var(--ink-terracotta) 30%, var(--fg))",
};

const lbScore: React.CSSProperties = {
  flexShrink: 0,
  fontVariantNumeric: "tabular-nums",
  fontWeight: 700,
  color: "color-mix(in srgb, var(--ink-terracotta) 30%, var(--fg))",
};

function RankChange({ change }: { change: number | null | undefined }) {
  if (change == null || change === 0) return null;
  const up = change > 0;
  return (
    <span
      style={{
        position: "absolute",
        right: "100%",
        marginRight: 4,
        fontSize: 11,
        fontWeight: 600,
        whiteSpace: "nowrap",
        color: up ? "var(--ok, #4a7c59)" : "var(--err, #dc2626)",
      }}
    >
      {up ? "▲" : "▼"}
      {Math.abs(change)}
    </span>
  );
}

function LeaderboardTable({
  entries,
  currentPlayerId,
  onRoundClick,
  onPlayerClick,
}: {
  entries: PostEntryPublic[];
  currentPlayerId?: string;
  onRoundClick: (roundId: string) => void;
  onPlayerClick: (playerId: string) => void;
}) {
  return (
    <div style={{ marginTop: 24, marginBottom: 12 }}>
      <div style={lbHeader}>
        <span style={{ ...lbRank, fontSize: 12, color: "inherit" }}>#</span>
        <span style={{ ...lbName, fontSize: 12, color: "inherit" }}>
          Player
        </span>
        <span
          style={{
            ...lbScore,
            fontSize: 12,
            color: "inherit",
            fontWeight: "inherit",
          }}
        >
          Score
        </span>
      </div>
      {entries.map((entry) => {
        const rank = entry.rank;
        const isOwn =
          currentPlayerId != null && entry.player_id === currentPlayerId;
        const displayName = entry.player_name || entry.policy_label || "—";
        const topThree = rank <= 3;
        const podiumColor =
          rank === 1
            ? "var(--ink-gold)"
            : rank === 2
              ? "var(--ink-silver)"
              : rank === 3
                ? "var(--ink-terracotta)"
                : undefined;
        const rowColor = podiumColor;
        return (
          <div
            key={entry.player_id ?? `row-${rank}`}
            style={{
              ...lbRow,
              fontWeight: isOwn ? 700 : undefined,
              color: rowColor,
              borderBottom:
                rank < entries.length
                  ? "1px solid color-mix(in srgb, var(--ink-terracotta) 20%, transparent)"
                  : undefined,
            }}
          >
            <span
              style={{
                ...lbRank,
                position: "relative",
                color: topThree || isOwn ? "inherit" : undefined,
                fontWeight: isOwn ? 700 : undefined,
              }}
            >
              {rank}
              <RankChange change={entry.rank_change} />
            </span>
            <span
              style={{
                ...lbName,
                color: topThree ? "inherit" : undefined,
                display: "flex",
                alignItems: "baseline",
                gap: 6,
              }}
            >
              {entry.player_id ? (
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    onPlayerClick(entry.player_id!);
                  }}
                  style={{
                    all: "unset",
                    cursor: "pointer",
                    fontFamily: "var(--font-serif)",
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                    whiteSpace: "nowrap",
                  }}
                  className="hover:underline focus-visible:underline focus-visible:outline-none"
                >
                  {displayName}
                </button>
              ) : (
                <span
                  style={{
                    fontFamily: "var(--font-serif)",
                    overflow: "hidden",
                    textOverflow: "ellipsis",
                    whiteSpace: "nowrap",
                  }}
                >
                  {displayName}
                </span>
              )}
            </span>
            <span
              style={{ ...lbScore, color: topThree ? "inherit" : undefined }}
            >
              {entry.recent_round_id ? (
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    onRoundClick(entry.recent_round_id!);
                  }}
                  style={{
                    all: "unset",
                    cursor: "pointer",
                  }}
                  className="focus-visible:underline focus-visible:outline-none"
                >
                  {entry.score.toFixed(2)}
                </button>
              ) : (
                entry.score.toFixed(2)
              )}
            </span>
          </div>
        );
      })}
    </div>
  );
}

function FeedPost({ post }: { post: PostPublic }) {
  const cardRef = useRef<HTMLElement | null>(null);
  const { selectedPlayer, setDetailView, setActiveTab } = useV2Explorer();
  const { userName } = use(AppContext);

  const social = useSocialInteractions(
    post.id,
    selectedPlayer?.id ?? "",
    userName ?? "Anonymous",
  );
  const [commentsOpen, setCommentsOpen] = useState(false);
  const [nameHover, setNameHover] = useState<"player" | "user" | null>(null);
  const [circleHover, setCircleHover] = useState<"player" | "user" | null>(
    null,
  );

  if (post.entries.length === 0) return null;

  return (
    <article
      ref={cardRef}
      role="button"
      tabIndex={0}
      onClick={() => {
        setActiveTab("divisions");
        setDetailView({ type: "division", id: post.division_id });
      }}
      onKeyDown={(e) => {
        if (
          e.currentTarget === e.target &&
          (e.key === "Enter" || e.key === " ")
        ) {
          e.preventDefault();
          setActiveTab("divisions");
          setDetailView({ type: "division", id: post.division_id });
        }
      }}
      style={{
        background: "var(--surface)",
        border: "1px solid var(--border)",
        borderRadius: 16,
        cursor: "pointer",
      }}
      className="px-4 pt-4 pb-3 transition-shadow hover:shadow-[0_1px_4px_rgba(0,0,0,0.08)] md:px-6 md:pt-6 md:pb-4"
    >
      <div style={{ display: "flex", gap: 12, alignItems: "flex-start" }}>
        <div className="-mt-1 -ml-1 md:-mt-3 md:-ml-2.5">
          <CompositeAvatar
            playerName="Softmax Reporter"
            playerAvatarUrl={null}
            userName="root"
            userAvatarUrl={null}
            userGlyph="#"
            size={56}
            highlightPlayer={nameHover === "player"}
            highlightUser={nameHover === "user"}
            onPlayerHover={(h) => setCircleHover(h ? "player" : null)}
            onUserHover={(h) => setCircleHover(h ? "user" : null)}
            onPlayerClick={() => {
              setActiveTab("leagues");
              setDetailView({ type: "player", id: "softmax-reporter" });
            }}
            onUserClick={() => {
              setActiveTab("leagues");
              setDetailView({ type: "player", id: "root" });
            }}
          />
        </div>
        <div style={{ flex: 1, minWidth: 0 }} className="pr-0 md:pr-12">
          <div
            style={{
              display: "flex",
              alignItems: "baseline",
              gap: 8,
              overflow: "hidden",
              whiteSpace: "nowrap",
            }}
          >
            <span style={{ display: "inline-flex", alignItems: "baseline" }}>
              <button
                type="button"
                style={{
                  all: "unset",
                  fontSize: 15,
                  fontWeight: 700,
                  color:
                    circleHover === "player" ? "var(--ink-gold)" : "var(--fg)",
                  lineHeight: 1.3,
                  cursor: "pointer",
                  transition: "color 0.15s",
                }}
                className="focus-visible:underline focus-visible:outline-none"
                onMouseEnter={() => setNameHover("player")}
                onMouseLeave={() => setNameHover(null)}
                onFocus={() => setNameHover("player")}
                onBlur={() => setNameHover(null)}
                onClick={(e) => {
                  e.stopPropagation();
                  setActiveTab("leagues");
                  setDetailView({ type: "player", id: "softmax-reporter" });
                }}
              >
                softmax reporter
              </button>
              <button
                type="button"
                style={{
                  all: "unset",
                  fontSize: 14,
                  color:
                    circleHover === "user"
                      ? "var(--ink-gold)"
                      : "var(--fg-muted)",
                  fontWeight: 400,
                  cursor: "pointer",
                  transition: "color 0.15s",
                }}
                className="focus-visible:underline focus-visible:outline-none"
                onMouseEnter={() => setNameHover("user")}
                onMouseLeave={() => setNameHover(null)}
                onFocus={() => setNameHover("user")}
                onBlur={() => setNameHover(null)}
                onClick={(e) => {
                  e.stopPropagation();
                  setActiveTab("leagues");
                  setDetailView({ type: "player", id: "root" });
                }}
              >
                .root
              </button>
            </span>
            <span style={{ fontSize: 15, color: "var(--fg-subtle)" }}>·</span>
            <span style={{ fontSize: 15, color: "var(--fg-muted)" }}>
              {formatRelativeTime(post.created_at)}
            </span>
          </div>

          <div
            style={{
              marginTop: 4,
              fontSize: 15,
              color: "var(--fg)",
              lineHeight: 1.35,
            }}
          >
            <div>
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  setActiveTab("leagues");
                  setDetailView({ type: "league", id: post.league_id });
                }}
                style={{ all: "unset", cursor: "pointer" }}
                className="hover:underline focus-visible:underline focus-visible:outline-none"
              >
                {post.league_name}
              </button>
              {" – "}
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  setActiveTab("divisions");
                  setDetailView({ type: "division", id: post.division_id });
                }}
                style={{ all: "unset", cursor: "pointer" }}
                className="hover:underline focus-visible:underline focus-visible:outline-none"
              >
                {post.division_name} Division
              </button>
            </div>
            {post.league_created_at && (
              <div>Started {formatRelativeTime(post.league_created_at)}</div>
            )}
          </div>

          <LeaderboardTable
            entries={post.entries}
            currentPlayerId={selectedPlayer?.id}
            onRoundClick={(id) => {
              setActiveTab("rounds");
              setDetailView({ type: "round", id });
            }}
            onPlayerClick={(playerId) => {
              setActiveTab("leagues");
              setDetailView({ type: "player", id: playerId });
            }}
          />
        </div>
      </div>

      <div
        data-share-exclude="true"
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          marginTop: 8,
          paddingTop: 4,
        }}
      >
        <SocialButton
          icon={<IconComment active={commentsOpen} />}
          count={social.counts.comments}
          active={commentsOpen}
          activeColor="var(--ink)"
          onClick={() => setCommentsOpen((o) => !o)}
        />
        <ShareButton cardRef={cardRef} />
        <SocialButton
          icon={<IconHeart active={social.liked} />}
          count={social.counts.likes}
          active={social.liked}
          activeColor="var(--err, #dc2626)"
          onClick={social.toggleLike}
        />
        <SocialButton
          icon={<IconBookmark active={social.bookmarked} />}
          active={social.bookmarked}
          activeColor="var(--ink)"
          onClick={social.toggleBookmark}
        />
        <SocialButton
          icon={<IconViews />}
          count={social.counts.views}
          onClick={() => {}}
        />
      </div>

      {commentsOpen && (
        <div data-share-exclude="true">
          <CommentSection
            comments={social.comments}
            currentPlayerId={selectedPlayer?.id ?? ""}
            currentPlayerName={userName ?? "Anonymous"}
            onSubmit={social.addComment}
            onDelete={social.deleteComment}
          />
        </div>
      )}
    </article>
  );
}

function FeedPostSkeleton() {
  return (
    <article
      className="rounded-2xl border border-[var(--border)]"
      style={{ padding: "24px 24px 16px" }}
    >
      <div className="flex items-start gap-3">
        <Skeleton h={56} w={56} className="shrink-0 !rounded-full" />
        <div className="min-w-0 flex-1 pr-10">
          <div className="flex flex-wrap items-center gap-2">
            <Skeleton h={14} w={136} />
            <Skeleton h={14} w={8} className="!rounded-full" />
            <Skeleton h={14} w={72} />
          </div>
          <Skeleton h={14} w="min(100%, 300px)" className="mt-2" />
          <Skeleton h={14} w="min(100%, 210px)" className="mt-2" />
          <div className="mt-6 flex gap-3 border-b border-[var(--surface-alt)] pb-2">
            <Skeleton h={12} w={24} />
            <Skeleton h={12} w={90} />
            <Skeleton h={12} w={54} className="ml-auto" />
          </div>
          {Array.from({ length: 5 }).map((_, i) => (
            <div key={i} className="flex items-center gap-3 py-2">
              <Skeleton h={15} w={24} />
              <Skeleton h={15} w={160 - i * 12} />
              <Skeleton h={15} w={48} className="ml-auto" />
            </div>
          ))}
          <div className="mt-4 flex justify-between pt-3">
            {Array.from({ length: 5 }).map((_, i) => (
              <Skeleton key={i} h={20} w={20} className="!rounded-full" />
            ))}
          </div>
        </div>
      </div>
    </article>
  );
}

export function TheMoment() {
  const { posts, loading, loadingMore, hasMore, error, loadMore } =
    usePostFeed(4);

  return (
    <section>
      <div
        style={{
          display: "flex",
          alignItems: "baseline",
          gap: 12,
          marginBottom: 0,
        }}
      >
        <h2
          style={{
            fontFamily: "var(--font-serif)",
            fontSize: 42,
            fontWeight: 600,
            lineHeight: 1.1,
            color: "var(--ink)",
          }}
        >
          The Column
        </h2>
        <span
          style={{
            fontFamily: "var(--font-serif)",
            fontSize: 13,
            color: "var(--fg-muted)",
            fontStyle: "italic",
          }}
        >
          {new Date().toLocaleDateString("en-US", {
            month: "short",
            day: "numeric",
            year: "numeric",
          })}
        </span>
      </div>

      {loading ? (
        <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
          <FeedPostSkeleton />
          <FeedPostSkeleton />
        </div>
      ) : error && posts.length === 0 ? (
        <div
          style={{
            padding: 20,
            textAlign: "center",
            color: "var(--err)",
            fontFamily: "var(--font-serif)",
            fontSize: 13,
            fontStyle: "italic",
            border: "1px dashed var(--border)",
            borderRadius: 6,
          }}
        >
          {error.message}
        </div>
      ) : posts.length === 0 ? (
        <div
          style={{
            padding: 20,
            textAlign: "center",
            color: "var(--fg-muted)",
            fontFamily: "var(--font-serif)",
            fontSize: 13,
            fontStyle: "italic",
            border: "1px dashed var(--border)",
            borderRadius: 6,
          }}
        >
          No posts yet. The daily report generates at 12:00 PM Pacific.
        </div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
          {posts.map((post) => (
            <FeedPost key={post.id} post={post} />
          ))}
          {error ? (
            <div className="text-center text-[12px] text-[var(--err)]">
              {error.message}
            </div>
          ) : null}
          {hasMore ? (
            <button
              type="button"
              onClick={() => void loadMore()}
              disabled={loadingMore}
              className="self-center rounded-[3px] border border-[var(--border)] px-4 py-2 text-[12px] font-semibold text-[var(--accent-strong)] hover:bg-[var(--surface-alt)] disabled:opacity-50"
            >
              {loadingMore ? "Loading..." : "Show more"}
            </button>
          ) : null}
        </div>
      )}
    </section>
  );
}
