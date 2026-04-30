"use client";

import { type ReactNode, FormEvent, useMemo, useState } from "react";
import Link from "next/link";
import { formatDistanceToNowStrict } from "date-fns";
import {
  autoUpdate,
  flip,
  FloatingPortal,
  offset,
  shift,
  useFloating,
  useFocus,
  useHover,
  useInteractions,
  type Placement,
} from "@floating-ui/react";

import { Table, TBody, TD, TH, THead, TR } from "@/components/Table";
import { buildFeedbackHref } from "./pageRoute";
import type {
  FeedbackSessionPersonSummary,
  FeedbackSessionSummary,
} from "./types";

const FONT_URL =
  "https://fonts.googleapis.com/css2?family=Merriweather:ital,opsz,wght@0,18..144,300..900;1,18..144,300..900&family=Merriweather+Sans:ital,wght@0,300..800;1,300..800&display=swap";

const sessionActionButtonClassName =
  "inline-flex h-6 w-6 translate-y-[1px] items-center justify-center rounded-full align-middle text-[#6b7ea6] transition hover:bg-[#f2ebd7] hover:text-[#0e2758]";
const disabledSessionActionClassName =
  "inline-flex h-6 w-6 translate-y-[1px] cursor-not-allowed items-center justify-center rounded-full align-middle text-[#b8c3d9]";

const renameActionClassName =
  "cursor-pointer text-xs font-semibold text-[#0e2758] underline-offset-4 hover:underline disabled:cursor-not-allowed disabled:opacity-50";
const createButtonClassName =
  "inline-flex h-10 items-center justify-center rounded-xl border border-[#0e2758] bg-[#0e2758] px-4 text-sm font-semibold text-[#fffdf4] transition hover:-translate-y-px hover:shadow-sm disabled:cursor-not-allowed disabled:opacity-60";
const timeCellClassName =
  "align-top whitespace-nowrap tabular-nums text-[#0e2758]";
const tooltipClassName =
  "z-[120] max-w-[280px] rounded-lg bg-[#0e2758] px-2.5 py-1.5 text-xs font-medium text-white shadow-lg";

function PencilIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
      className="h-3.5 w-3.5"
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
      className="h-3.5 w-3.5"
    >
      <path d="M10 18a2 2 0 1 0 4 0a2 2 0 1 0 -4 0" />
      <path d="M5 6a2 2 0 1 0 4 0a2 2 0 1 0 -4 0" />
      <path d="M15 6a2 2 0 1 0 4 0a2 2 0 1 0 -4 0" />
      <path d="M7 8v2a2 2 0 0 0 2 2h6a2 2 0 0 0 2 -2v-2" />
      <path d="M12 12v4" />
    </svg>
  );
}

function ArchiveIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
      className="h-3.5 w-3.5"
    >
      <path d="M4.5 6.5h15" />
      <path d="M6 6.5h12v10.8a2.2 2.2 0 0 1-2.2 2.2H8.2A2.2 2.2 0 0 1 6 17.3V6.5Z" />
      <path d="m9.5 12 2.5 2.5 2.5-2.5" />
      <path d="M12 9v5.5" />
    </svg>
  );
}

function UnarchiveIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
      className="h-3.5 w-3.5"
    >
      <path d="M4.5 6.5h15" />
      <path d="M6 6.5h12v10.8a2.2 2.2 0 0 1-2.2 2.2H8.2A2.2 2.2 0 0 1 6 17.3V6.5Z" />
      <path d="m9.5 11.5 2.5-2.5 2.5 2.5" />
      <path d="M12 14.5V9" />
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
      className="h-3.5 w-3.5"
    >
      <path d="M4.5 6.5h15" />
      <path d="M9.5 4.5h5" />
      <path d="M8 6.5v11a1.5 1.5 0 0 0 1.5 1.5h5a1.5 1.5 0 0 0 1.5-1.5v-11" />
      <path d="M10 10v5.5" />
      <path d="M14 10v5.5" />
    </svg>
  );
}

function FeedbackIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.15"
      strokeLinecap="round"
      strokeLinejoin="round"
      className="h-[2.15em] w-[2.15em] flex-shrink-0"
      aria-hidden="true"
    >
      <path
        d="M12.5 4.1C14.9 4 16.3 5.1 16.4 6.8C16.5 8 15.8 9.1 14.7 9.8L14.8 12.2L17.2 14.1C17.6 14.5 17.3 15.2 16.6 15.2H13.7L13.6 20L12.7 20.9L11.5 15.3H8.4C7.8 15.3 7.4 14.6 7.9 14.2L10.3 12L10.1 9.8C9 9.4 8.1 8.3 8 7C7.8 5.4 10.1 4.3 12.5 4.1Z"
        fill="currentColor"
        stroke="none"
        transform="rotate(24 12 12)"
      />
      <path d="M12.1 9.8L12.3 13.1" transform="rotate(24 12 12)" />
    </svg>
  );
}

function SectionHeading({ children }: { children: ReactNode }) {
  return (
    <h2
      className="inline-block pb-[0.1em] text-[24px] leading-[32px] font-bold text-[#0e2758]"
      style={{
        fontFamily: "'Merriweather Sans', sans-serif",
        background: "url('/Assets/ul.svg') no-repeat bottom / 100% 0.45em",
      }}
    >
      {children}
    </h2>
  );
}

function buildOpenHref(session: FeedbackSessionSummary): string {
  const mostRecentlyMarkedPage = session.pages.reduce<
    FeedbackSessionSummary["pages"][number] | null
  >((latest, page) => {
    if (!latest) {
      return page;
    }

    return new Date(page.updatedAt).getTime() >
      new Date(latest.updatedAt).getTime()
      ? page
      : latest;
  }, null);

  return buildFeedbackHref(
    mostRecentlyMarkedPage?.pageRoute ?? session.lastActiveRoute ?? "/",
    session.id,
  );
}

function formatRelativeTime(timestamp: string): string {
  const relativeTime = formatDistanceToNowStrict(new Date(timestamp), {
    addSuffix: true,
  });

  if (
    relativeTime === "0 seconds ago" ||
    relativeTime === "1 second ago" ||
    relativeTime.endsWith(" seconds ago")
  ) {
    return "just now";
  }

  return relativeTime
    .replace(" minute ago", "m ago")
    .replace(" minutes ago", "m ago")
    .replace(" hour ago", "h ago")
    .replace(" hours ago", "h ago")
    .replace(" day ago", "d ago")
    .replace(" days ago", "d ago")
    .replace(" month ago", "mo ago")
    .replace(" months ago", "mo ago")
    .replace(" year ago", "y ago")
    .replace(" years ago", "y ago");
}

function formatAbsoluteTime(timestamp: string): string {
  return new Intl.DateTimeFormat("en-US", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(timestamp));
}

function formatPageLabel(route: string): string {
  return route === "/" ? "/" : route;
}

function formatPageTooltip(route: string, entryCount: number): string {
  return `${entryCount} ${entryCount === 1 ? "mark" : "marks"} on softmax.com${route}`;
}

function formatPersonLabel(person: FeedbackSessionPersonSummary): string {
  const name = person.actor.name?.trim();
  if (name) {
    return `${name.split(/\s+/)[0]!} ${person.markCount}`;
  }

  const email = person.actor.email?.trim();
  if (email) {
    return `${email.split("@")[0]!} ${person.markCount}`;
  }

  return `Unknown ${person.markCount}`;
}

function formatPersonTooltip(
  person: FeedbackSessionPersonSummary,
  { isCreator = false }: { isCreator?: boolean } = {},
): string {
  const identity =
    person.actor.email?.trim() ?? person.actor.name?.trim() ?? "Unknown";
  return `${person.markCount} ${person.markCount === 1 ? "mark" : "marks"} from ${identity}${isCreator ? " (creator)" : ""}`;
}

function buildPeopleForSession(
  session: FeedbackSessionSummary,
): FeedbackSessionPersonSummary[] {
  const creatorPerson = session.people.find(
    (person) => person.actor.id === session.createdBy.id,
  ) ?? {
    actor: session.createdBy,
    markCount: 0,
  };

  return [
    creatorPerson,
    ...session.people.filter(
      (person) => person.actor.id !== session.createdBy.id,
    ),
  ].sort((a, b) => {
    if (b.markCount !== a.markCount) {
      return b.markCount - a.markCount;
    }

    if (a.actor.id === session.createdBy.id) {
      return -1;
    }

    if (b.actor.id === session.createdBy.id) {
      return 1;
    }

    const aLabel = a.actor.name?.trim() || a.actor.email?.trim() || a.actor.id;
    const bLabel = b.actor.name?.trim() || b.actor.email?.trim() || b.actor.id;
    return aLabel.localeCompare(bLabel);
  });
}

function formatDeleteTooltip(session: FeedbackSessionSummary): string {
  const creatorIdentity =
    session.createdBy.email?.trim() ??
    session.createdBy.name?.trim() ??
    "Unknown";
  return `Only the creator ${creatorIdentity} can delete their feedback session`;
}

function formatOpenTooltip(_session: FeedbackSessionSummary): string {
  return "View and edit feedback";
}

type TooltipPillProps = {
  label: string;
  tooltip: string;
  tone: "blue" | "sand";
};

function TooltipWrap({
  children,
  placement = "bottom",
  tooltip,
}: {
  children: ReactNode;
  placement?: Placement;
  tooltip: string;
}) {
  const [isOpen, setIsOpen] = useState(false);
  const { refs, floatingStyles, context } = useFloating({
    open: isOpen,
    onOpenChange: setIsOpen,
    placement,
    strategy: "fixed",
    whileElementsMounted: autoUpdate,
    middleware: [offset(8), flip({ padding: 8 }), shift({ padding: 8 })],
  });
  const hover = useHover(context, { move: false });
  const focus = useFocus(context);
  const { getReferenceProps, getFloatingProps } = useInteractions([
    hover,
    focus,
  ]);

  return (
    <>
      <span
        ref={refs.setReference}
        {...getReferenceProps()}
        className="inline-flex items-center"
      >
        {children}
      </span>
      {isOpen ? (
        <FloatingPortal>
          <div
            ref={refs.setFloating}
            {...getFloatingProps({
              style: floatingStyles,
              className: tooltipClassName,
            })}
          >
            {tooltip}
          </div>
        </FloatingPortal>
      ) : null}
    </>
  );
}

function TooltipPill({ label, tooltip, tone }: TooltipPillProps) {
  const pillClassName =
    tone === "blue"
      ? "bg-[#f4f7fb] text-[#0e2758]"
      : "bg-[#f2ebd7] text-[#0e2758]";

  return (
    <TooltipWrap tooltip={tooltip}>
      <span
        tabIndex={0}
        className={`inline-flex rounded-full px-2.5 py-1 text-xs font-medium transition outline-none focus-visible:ring-2 focus-visible:ring-[#0e2758]/20 ${pillClassName}`}
      >
        {label}
      </span>
    </TooltipWrap>
  );
}

type Props = {
  initialSessions: FeedbackSessionSummary[];
};

export function FeedbackDashboard({ initialSessions }: Props) {
  const [createName, setCreateName] = useState("");
  const [isCreating, setIsCreating] = useState(false);
  const [isMutatingSessionId, setIsMutatingSessionId] = useState<string | null>(
    null,
  );
  const [renameSessionId, setRenameSessionId] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState("");
  const [sessions, setSessions] = useState(initialSessions);
  const sortedSessions = useMemo(
    () =>
      [...sessions].sort(
        (a, b) =>
          new Date(b.updatedAt).getTime() - new Date(a.updatedAt).getTime(),
      ),
    [sessions],
  );
  const activeSessions = sortedSessions.filter(
    (session) => !session.archivedAt,
  );
  const archivedSessions = sortedSessions.filter(
    (session) => session.archivedAt,
  );

  async function createSession(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsCreating(true);

    const response = await fetch("/api/feedback/sessions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: createName.trim() || undefined }),
    });

    setIsCreating(false);
    if (!response.ok) {
      return;
    }

    const payload: { session: FeedbackSessionSummary } = await response.json();
    setCreateName("");
    window.location.assign(buildOpenHref(payload.session));
  }

  async function patchSession(
    session: FeedbackSessionSummary,
    body: { archived?: boolean; name?: string },
  ) {
    setIsMutatingSessionId(session.id);
    const response = await fetch(`/api/feedback/sessions/${session.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    setIsMutatingSessionId(null);

    if (!response.ok) {
      return null;
    }

    const payload: { session: FeedbackSessionSummary } = await response.json();
    setSessions((current) =>
      current.map((candidate) =>
        candidate.id === session.id ? payload.session : candidate,
      ),
    );
    return payload.session;
  }

  function startRenamingSession(session: FeedbackSessionSummary) {
    setRenameSessionId(session.id);
    setRenameValue(session.name);
  }

  function stopRenamingSession() {
    setRenameSessionId(null);
    setRenameValue("");
  }

  async function submitRenameSession(session: FeedbackSessionSummary) {
    const name = renameValue.trim();
    if (!name || name === session.name) {
      stopRenamingSession();
      return;
    }

    await patchSession(session, { name });
    stopRenamingSession();
  }

  async function setSessionArchived(
    session: FeedbackSessionSummary,
    archived: boolean,
  ) {
    await patchSession(session, { archived });
  }

  async function forkSession(session: FeedbackSessionSummary) {
    setIsMutatingSessionId(session.id);
    const response = await fetch(`/api/feedback/sessions/${session.id}/fork`, {
      method: "POST",
    });
    setIsMutatingSessionId(null);

    if (!response.ok) {
      return;
    }

    const payload: { session: FeedbackSessionSummary } = await response.json();
    window.location.assign(buildOpenHref(payload.session));
  }

  async function deleteSession(session: FeedbackSessionSummary) {
    if (
      !window.confirm(
        `Delete "${session.name}"? This will permanently remove the session and its feedback.`,
      )
    ) {
      return;
    }

    setIsMutatingSessionId(session.id);
    const response = await fetch(`/api/feedback/sessions/${session.id}`, {
      method: "DELETE",
    });
    setIsMutatingSessionId(null);

    if (!response.ok) {
      return;
    }

    setSessions((current) =>
      current.filter((candidate) => candidate.id !== session.id),
    );
    if (renameSessionId === session.id) {
      stopRenamingSession();
    }
  }

  function renderSessionRows(
    sessionList: FeedbackSessionSummary[],
    { archived }: { archived: boolean },
  ) {
    return sessionList.map((session) => {
      const isMutating = isMutatingSessionId === session.id;
      const isRenaming = renameSessionId === session.id;

      return (
        <TR key={session.id}>
          <TD className="align-top">
            <div className="space-y-1">
              {isRenaming ? (
                <form
                  className="flex items-center gap-3"
                  onSubmit={(event) => {
                    event.preventDefault();
                    void submitRenameSession(session);
                  }}
                >
                  <input
                    value={renameValue}
                    onChange={(event) => setRenameValue(event.target.value)}
                    className="min-w-0 flex-1 rounded-xl border border-[#d6cfbe] bg-white px-3 py-2 text-sm font-medium text-[#0e2758] transition outline-none focus:border-[#0e2758]"
                    aria-label="Session name"
                    autoFocus
                  />
                  <div className="flex shrink-0 items-center gap-3">
                    <button
                      type="submit"
                      disabled={isMutating}
                      className={renameActionClassName}
                    >
                      Save
                    </button>
                    <button
                      type="button"
                      onClick={stopRenamingSession}
                      disabled={isMutating}
                      className={renameActionClassName}
                    >
                      Cancel
                    </button>
                  </div>
                </form>
              ) : (
                <div className="flex flex-wrap items-center gap-0.5 text-[#0e2758]">
                  <TooltipWrap
                    tooltip={formatOpenTooltip(session)}
                    placement="bottom-start"
                  >
                    <Link
                      href={buildOpenHref(session)}
                      className="ias-link font-semibold focus-visible:outline-none"
                    >
                      {session.name}
                    </Link>
                  </TooltipWrap>
                  {session.canManage && (
                    <TooltipWrap tooltip="Rename">
                      <button
                        type="button"
                        onClick={() => startRenamingSession(session)}
                        disabled={isMutating}
                        className={sessionActionButtonClassName}
                        aria-label="Rename"
                      >
                        <PencilIcon />
                      </button>
                    </TooltipWrap>
                  )}
                  <TooltipWrap tooltip="Fork">
                    <button
                      type="button"
                      onClick={() => void forkSession(session)}
                      disabled={isMutating}
                      className={sessionActionButtonClassName}
                      aria-label="Fork"
                    >
                      <ForkIcon />
                    </button>
                  </TooltipWrap>
                  {session.canManage && (
                    <TooltipWrap tooltip={archived ? "Unarchive" : "Archive"}>
                      <button
                        type="button"
                        onClick={() =>
                          void setSessionArchived(session, !archived)
                        }
                        disabled={isMutating}
                        className={sessionActionButtonClassName}
                        aria-label={archived ? "Unarchive" : "Archive"}
                      >
                        {archived ? <UnarchiveIcon /> : <ArchiveIcon />}
                      </button>
                    </TooltipWrap>
                  )}
                  {session.canDelete ? (
                    <TooltipWrap tooltip="Delete">
                      <button
                        type="button"
                        onClick={() => void deleteSession(session)}
                        disabled={isMutating}
                        className={sessionActionButtonClassName}
                        aria-label="Delete"
                      >
                        <TrashIcon />
                      </button>
                    </TooltipWrap>
                  ) : (
                    <TooltipWrap tooltip={formatDeleteTooltip(session)}>
                      <span
                        aria-label="Delete unavailable"
                        className={disabledSessionActionClassName}
                      >
                        <TrashIcon />
                      </span>
                    </TooltipWrap>
                  )}
                </div>
              )}
              {session.forkedFromName ? (
                <div className="text-xs text-[#6b7ea6]">
                  Forked from {session.forkedFromName}
                </div>
              ) : null}
            </div>
          </TD>
          <TD className="align-top">
            <div className="flex flex-wrap gap-2">
              {buildPeopleForSession(session).map((person) => (
                <TooltipPill
                  key={person.actor.id}
                  label={formatPersonLabel(person)}
                  tooltip={
                    person.actor.id === session.createdBy.id
                      ? formatPersonTooltip(person, { isCreator: true })
                      : formatPersonTooltip(person)
                  }
                  tone="blue"
                />
              ))}
            </div>
          </TD>
          <TD className="align-top">
            {session.pages.length === 0 ? (
              <span className="text-xs text-[#6b7ea6]">No pages marked</span>
            ) : (
              <div className="flex flex-wrap gap-2">
                {session.pages.map((page) => (
                  <TooltipPill
                    key={page.pageRoute}
                    label={`${formatPageLabel(page.pageRoute)} ${page.entryCount}`}
                    tooltip={formatPageTooltip(page.pageRoute, page.entryCount)}
                    tone="sand"
                  />
                ))}
              </div>
            )}
          </TD>
          <TD className={timeCellClassName}>
            <TooltipWrap
              tooltip={formatAbsoluteTime(session.updatedAt)}
              placement="bottom-end"
            >
              <span>{formatRelativeTime(session.updatedAt)}</span>
            </TooltipWrap>
          </TD>
          <TD className={timeCellClassName}>
            <TooltipWrap
              tooltip={formatAbsoluteTime(session.createdAt)}
              placement="bottom-end"
            >
              <span>{formatRelativeTime(session.createdAt)}</span>
            </TooltipWrap>
          </TD>
        </TR>
      );
    });
  }

  return (
    <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-8 px-4 py-12 sm:px-6">
      <style>{`@import url('${FONT_URL}');`}</style>
      <section>
        <header className="flex flex-wrap items-center gap-3">
          <Link
            href="/"
            className="flex shrink-0 items-center gap-3 text-inherit no-underline"
          >
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src="/Assets/Softmax brand mark.svg"
              alt=""
              aria-hidden="true"
              className="h-[42px] w-auto"
            />
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src="/Assets/softmax_wordmark.png"
              alt="Softmax"
              className="h-6 w-auto"
            />
          </Link>

          <span
            aria-hidden="true"
            className="text-[36px] leading-none font-light text-[#ccc]"
          >
            /
          </span>

          <span className="flex items-center gap-2 text-black">
            <FeedbackIcon />
            <span
              className="pb-[0.1em] text-[30px] leading-[38px] font-bold"
              style={{
                fontFamily: "'Merriweather Sans', sans-serif",
                background:
                  "url('/Assets/ul.svg') no-repeat bottom / 100% 0.5em",
              }}
            >
              Feedback
            </span>
          </span>
        </header>
        <div
          style={{
            font: "400 17px/30px 'Merriweather', serif",
            maxWidth: "38rem",
            margin: "1rem 0 0",
            color: "black",
          }}
        >
          <p style={{ margin: 0 }}>
            Feedback sessions let you mark up the website to leave feedback.
          </p>
          <p style={{ margin: "0.35rem 0 0" }}>
            To share a feedback session, just copy the URL from your browser and
            send it to someone. They’re only visible to Softmax team members.
          </p>
          <p style={{ margin: "0.35rem 0 0" }}>
            Feedback sessions can be acted on by coding agents. V2 will let you
            interact with a coding agent in a sidebar in your browser, and see
            changes from real code live, and publish a PR.
          </p>
        </div>
      </section>

      <section className="rounded-3xl border border-softblue-900/10 bg-white/90 p-6 shadow-[0_22px_50px_rgba(14,39,88,0.08)]">
        <div className="mb-5">
          <SectionHeading>Start a feedback session</SectionHeading>
        </div>
        <form
          className="flex flex-col gap-3 sm:flex-row sm:items-center"
          onSubmit={createSession}
        >
          <input
            value={createName}
            onChange={(event) => setCreateName(event.target.value)}
            placeholder='Session name, e.g. "Homepage nav review"'
            className="w-full flex-1 rounded-xl border border-[#d6cfbe] bg-white px-4 py-3 text-sm text-[#0e2758] transition outline-none focus:border-[#0e2758]"
            aria-label="Session name"
          />
          <div>
            <button
              type="submit"
              disabled={isCreating}
              className={createButtonClassName}
            >
              {isCreating ? "Starting..." : "Start"}
            </button>
          </div>
        </form>
      </section>

      <section className="rounded-3xl border border-softblue-900/10 bg-white/90 p-6 shadow-[0_22px_50px_rgba(14,39,88,0.08)]">
        <div className="mb-5">
          <SectionHeading>View and edit feedback sessions</SectionHeading>
        </div>
        <div className="overflow-x-auto">
          {activeSessions.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-[#d6cfbe] px-6 py-10 text-center text-sm text-[#4a5f8c]">
              No sessions.
            </div>
          ) : (
            <Table fixed className="min-w-[760px]">
              <THead>
                <TH className="w-[34%]">Name</TH>
                <TH className="w-[20%]">People</TH>
                <TH className="w-[24%]">Pages marked</TH>
                <TH className="w-[12%]">Updated</TH>
                <TH className="w-[10%]">Created</TH>
              </THead>
              <TBody>
                {renderSessionRows(activeSessions, { archived: false })}
              </TBody>
            </Table>
          )}
        </div>
      </section>

      <section className="rounded-3xl border border-softblue-900/10 bg-white/90 p-6 shadow-[0_22px_50px_rgba(14,39,88,0.08)]">
        <div className="mb-5">
          <SectionHeading>Archived sessions</SectionHeading>
        </div>
        <div className="overflow-x-auto">
          {archivedSessions.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-[#d6cfbe] px-6 py-10 text-center text-sm text-[#4a5f8c]">
              No archived sessions.
            </div>
          ) : (
            <Table fixed className="min-w-[760px]">
              <THead>
                <TH className="w-[34%]">Name</TH>
                <TH className="w-[20%]">People</TH>
                <TH className="w-[24%]">Pages marked</TH>
                <TH className="w-[12%]">Updated</TH>
                <TH className="w-[10%]">Created</TH>
              </THead>
              <TBody>
                {renderSessionRows(archivedSessions, { archived: true })}
              </TBody>
            </Table>
          )}
        </div>
      </section>
    </main>
  );
}
