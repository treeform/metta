import "server-only";

import { Prisma } from "@/generated/prisma/client";
import { prisma } from "@/lib/db/prisma";
import {
  canDeleteFeedbackMark,
  canDeleteFeedbackSession,
  canManageFeedbackSession,
  canMutateFeedbackMark,
} from "./permissions";
import type {
  FeedbackActor,
  FeedbackCommentRecord,
  FeedbackPageData,
  FeedbackSessionDetail,
  FeedbackSessionExportData,
  FeedbackSessionPersonSummary,
  FeedbackSessionSummary,
  FeedbackTextCommentRecord,
  FeedbackTextEditRecord,
} from "./types";

const feedbackSessionInclude = {
  createdBy: {
    select: {
      id: true,
      name: true,
      email: true,
    },
  },
  forkedFrom: {
    select: {
      id: true,
      name: true,
    },
  },
  _count: {
    select: {
      comments: true,
      textComments: true,
      textEdits: true,
    },
  },
  comments: {
    select: {
      pageRoute: true,
      createdAt: true,
      author: {
        select: {
          id: true,
          name: true,
          email: true,
        },
      },
    },
  },
  textEdits: {
    select: {
      pageRoute: true,
      createdAt: true,
      author: {
        select: {
          id: true,
          name: true,
          email: true,
        },
      },
    },
  },
  textComments: {
    select: {
      pageRoute: true,
      createdAt: true,
      author: {
        select: {
          id: true,
          name: true,
          email: true,
        },
      },
    },
  },
} satisfies Prisma.FeedbackSessionInclude;

const feedbackCommentInclude = {
  author: {
    select: {
      id: true,
      name: true,
      email: true,
    },
  },
} satisfies Prisma.FeedbackCommentInclude;

const feedbackTextEditInclude = {
  author: {
    select: {
      id: true,
      name: true,
      email: true,
    },
  },
} satisfies Prisma.FeedbackTextEditInclude;

const feedbackTextCommentInclude = {
  author: {
    select: {
      id: true,
      name: true,
      email: true,
    },
  },
} satisfies Prisma.FeedbackTextCommentInclude;

type FeedbackSessionRecord = Prisma.FeedbackSessionGetPayload<{
  include: typeof feedbackSessionInclude;
}>;

type FeedbackCommentRow = Prisma.FeedbackCommentGetPayload<{
  include: typeof feedbackCommentInclude;
}>;

type FeedbackTextEditRow = Prisma.FeedbackTextEditGetPayload<{
  include: typeof feedbackTextEditInclude;
}>;

type FeedbackTextCommentRow = Prisma.FeedbackTextCommentGetPayload<{
  include: typeof feedbackTextCommentInclude;
}>;

export type FeedbackMutationResult<T> =
  | { kind: "success"; value: T }
  | { kind: "not_found" }
  | { kind: "forbidden" };

export type FeedbackDeleteResult =
  | { kind: "success" }
  | { kind: "not_found" }
  | { kind: "forbidden" };

function buildDefaultFeedbackSessionName(now: Date = new Date()): string {
  return `Untitled ${new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(now)}`;
}

function buildFeedbackActor(actor: {
  id: string;
  name: string | null;
  email: string | null;
}): FeedbackActor {
  return {
    id: actor.id,
    name: actor.name,
    email: actor.email,
  };
}

function buildFeedbackSessionSummary(
  session: FeedbackSessionRecord,
  viewerId: string,
): FeedbackSessionSummary {
  const commentCount = session._count.comments;
  const textCommentCount = session._count.textComments;
  const textEditCount = session._count.textEdits;

  return {
    id: session.id,
    name: session.name,
    createdBy: buildFeedbackActor(session.createdBy),
    people: summarizeFeedbackSessionPeople(session),
    createdAt: session.createdAt.toISOString(),
    updatedAt: session.updatedAt.toISOString(),
    archivedAt: session.archivedAt?.toISOString() ?? null,
    lastActiveRoute: session.lastActiveRoute,
    pages: summarizeFeedbackSessionPages(session),
    forkedFromId: session.forkedFromId,
    forkedFromName: session.forkedFrom?.name ?? null,
    commentCount,
    textCommentCount,
    textEditCount,
    entryCount: commentCount + textCommentCount + textEditCount,
    canManage: canManageFeedbackSession(session, viewerId),
    canDelete: canDeleteFeedbackSession(session, viewerId),
  };
}

type FeedbackSessionPageEntry = {
  pageRoute: string;
  createdAt: Date;
};

type FeedbackSessionPersonEntry = {
  author: {
    id: string;
    name: string | null;
    email: string | null;
  };
};

export function summarizeFeedbackSessionPages(session: {
  comments: FeedbackSessionPageEntry[];
  textComments: FeedbackSessionPageEntry[];
  textEdits: FeedbackSessionPageEntry[];
}) {
  const pageMap = new Map<
    string,
    {
      entryCount: number;
      updatedAt: Date;
    }
  >();

  for (const entry of [
    ...session.comments,
    ...session.textComments,
    ...session.textEdits,
  ]) {
    const current = pageMap.get(entry.pageRoute);
    if (!current) {
      pageMap.set(entry.pageRoute, {
        entryCount: 1,
        updatedAt: entry.createdAt,
      });
      continue;
    }

    pageMap.set(entry.pageRoute, {
      entryCount: current.entryCount + 1,
      updatedAt:
        current.updatedAt > entry.createdAt
          ? current.updatedAt
          : entry.createdAt,
    });
  }

  return Array.from(pageMap.entries())
    .map(([pageRoute, value]) => ({
      pageRoute,
      entryCount: value.entryCount,
      updatedAt: value.updatedAt.toISOString(),
    }))
    .sort((a, b) => {
      if (b.entryCount !== a.entryCount) {
        return b.entryCount - a.entryCount;
      }

      return new Date(b.updatedAt).getTime() - new Date(a.updatedAt).getTime();
    });
}

export function summarizeFeedbackSessionPeople(session: {
  comments: FeedbackSessionPersonEntry[];
  textComments: FeedbackSessionPersonEntry[];
  textEdits: FeedbackSessionPersonEntry[];
}): FeedbackSessionPersonSummary[] {
  const peopleById = new Map<string, FeedbackSessionPersonSummary>();

  for (const entry of [
    ...session.comments,
    ...session.textComments,
    ...session.textEdits,
  ]) {
    const current = peopleById.get(entry.author.id);
    if (current) {
      current.markCount += 1;
      continue;
    }

    peopleById.set(entry.author.id, {
      actor: buildFeedbackActor(entry.author),
      markCount: 1,
    });
  }

  return Array.from(peopleById.values()).sort((a, b) => {
    if (b.markCount !== a.markCount) {
      return b.markCount - a.markCount;
    }

    const aLabel = a.actor.name?.trim() || a.actor.email?.trim() || a.actor.id;
    const bLabel = b.actor.name?.trim() || b.actor.email?.trim() || b.actor.id;
    return aLabel.localeCompare(bLabel);
  });
}

function buildFeedbackComment(
  comment: FeedbackCommentRow,
): FeedbackCommentRecord {
  return {
    id: comment.id,
    sessionId: comment.sessionId,
    author: buildFeedbackActor(comment.author),
    pageRoute: comment.pageRoute,
    pageUrl: comment.pageUrl,
    selector: comment.selector,
    targetText: comment.targetText,
    rectX: comment.rectX,
    rectY: comment.rectY,
    rectWidth: comment.rectWidth,
    rectHeight: comment.rectHeight,
    viewportWidth: comment.viewportWidth,
    viewportHeight: comment.viewportHeight,
    body: comment.body,
    createdAt: comment.createdAt.toISOString(),
    updatedAt: comment.updatedAt.toISOString(),
  };
}

function buildFeedbackTextEdit(
  textEdit: FeedbackTextEditRow,
): FeedbackTextEditRecord {
  return {
    id: textEdit.id,
    sessionId: textEdit.sessionId,
    author: buildFeedbackActor(textEdit.author),
    pageRoute: textEdit.pageRoute,
    pageUrl: textEdit.pageUrl,
    selector: textEdit.selector,
    targetText: textEdit.targetText,
    rectX: textEdit.rectX,
    rectY: textEdit.rectY,
    rectWidth: textEdit.rectWidth,
    rectHeight: textEdit.rectHeight,
    viewportWidth: textEdit.viewportWidth,
    viewportHeight: textEdit.viewportHeight,
    beforeText: textEdit.beforeText,
    afterText: textEdit.afterText,
    createdAt: textEdit.createdAt.toISOString(),
  };
}

function buildFeedbackTextComment(
  textComment: FeedbackTextCommentRow,
): FeedbackTextCommentRecord {
  return {
    id: textComment.id,
    sessionId: textComment.sessionId,
    author: buildFeedbackActor(textComment.author),
    pageRoute: textComment.pageRoute,
    pageUrl: textComment.pageUrl,
    anchorSelector: textComment.anchorSelector,
    selectedText: textComment.selectedText,
    quotePrefix: textComment.quotePrefix,
    quoteSuffix: textComment.quoteSuffix,
    startOffset: textComment.startOffset,
    endOffset: textComment.endOffset,
    rectX: textComment.rectX,
    rectY: textComment.rectY,
    rectWidth: textComment.rectWidth,
    rectHeight: textComment.rectHeight,
    viewportWidth: textComment.viewportWidth,
    viewportHeight: textComment.viewportHeight,
    body: textComment.body,
    createdAt: textComment.createdAt.toISOString(),
    updatedAt: textComment.updatedAt.toISOString(),
  };
}

async function loadFeedbackSessionRecord(
  id: string,
): Promise<FeedbackSessionRecord | null> {
  return prisma.feedbackSession.findUnique({
    where: { id },
    include: feedbackSessionInclude,
  });
}

export async function listFeedbackSessions(
  viewerId: string,
  { includeArchived = false }: { includeArchived?: boolean } = {},
): Promise<FeedbackSessionSummary[]> {
  const sessions = await prisma.feedbackSession.findMany({
    where: includeArchived ? undefined : { archivedAt: null },
    include: feedbackSessionInclude,
    orderBy: { updatedAt: "desc" },
  });

  return sessions.map((session) =>
    buildFeedbackSessionSummary(session, viewerId),
  );
}

export async function loadFeedbackSession(
  id: string,
  viewerId: string,
  { includeArchived = false }: { includeArchived?: boolean } = {},
): Promise<FeedbackSessionDetail | null> {
  const session = await loadFeedbackSessionRecord(id);
  if (!session || (!includeArchived && session.archivedAt)) {
    return null;
  }

  return buildFeedbackSessionSummary(session, viewerId);
}

export async function createFeedbackSession(params: {
  createdById: string;
  lastActiveRoute?: string;
  name?: string;
}): Promise<FeedbackSessionDetail> {
  const session = await prisma.feedbackSession.create({
    data: {
      name: params.name?.trim() || buildDefaultFeedbackSessionName(),
      createdById: params.createdById,
      lastActiveRoute: params.lastActiveRoute ?? null,
    },
    include: feedbackSessionInclude,
  });

  return buildFeedbackSessionSummary(session, params.createdById);
}

export async function updateFeedbackSession(params: {
  archived?: boolean;
  id: string;
  lastActiveRoute?: string;
  name?: string;
  viewerId: string;
}): Promise<FeedbackSessionDetail | null> {
  const currentSession = await loadFeedbackSessionRecord(params.id);
  if (!currentSession) {
    return null;
  }

  const session = await prisma.feedbackSession.update({
    where: { id: params.id },
    data: {
      ...(params.name !== undefined ? { name: params.name.trim() } : {}),
      ...(params.lastActiveRoute !== undefined
        ? { lastActiveRoute: params.lastActiveRoute }
        : {}),
      ...(params.archived !== undefined
        ? { archivedAt: params.archived ? new Date() : null }
        : {}),
    },
    include: feedbackSessionInclude,
  });

  return buildFeedbackSessionSummary(session, params.viewerId);
}

export async function deleteFeedbackSession(params: {
  id: string;
  viewerId: string;
}): Promise<FeedbackDeleteResult> {
  const currentSession = await loadFeedbackSessionRecord(params.id);
  if (!currentSession) {
    return { kind: "not_found" };
  }

  if (!canDeleteFeedbackSession(currentSession, params.viewerId)) {
    return { kind: "forbidden" };
  }

  await prisma.feedbackSession.delete({
    where: { id: params.id },
  });

  return { kind: "success" };
}

export async function forkFeedbackSession(params: {
  id: string;
  viewerId: string;
}): Promise<FeedbackSessionDetail | null> {
  const sourceSession = await prisma.feedbackSession.findUnique({
    where: { id: params.id },
    include: {
      comments: true,
      textComments: true,
      textEdits: true,
    },
  });

  if (!sourceSession || sourceSession.archivedAt) {
    return null;
  }

  const fork = await prisma.$transaction(async (tx) => {
    const nextSession = await tx.feedbackSession.create({
      data: {
        name: `Fork of ${sourceSession.name}`,
        createdById: params.viewerId,
        forkedFromId: sourceSession.id,
        lastActiveRoute: sourceSession.lastActiveRoute,
      },
      include: feedbackSessionInclude,
    });

    if (sourceSession.comments.length > 0) {
      await tx.feedbackComment.createMany({
        data: sourceSession.comments.map((comment) => ({
          sessionId: nextSession.id,
          authorId: comment.authorId,
          pageRoute: comment.pageRoute,
          pageUrl: comment.pageUrl,
          selector: comment.selector,
          targetText: comment.targetText,
          rectX: comment.rectX,
          rectY: comment.rectY,
          rectWidth: comment.rectWidth,
          rectHeight: comment.rectHeight,
          viewportWidth: comment.viewportWidth,
          viewportHeight: comment.viewportHeight,
          body: comment.body,
          createdAt: comment.createdAt,
          updatedAt: comment.updatedAt,
        })),
      });
    }

    if (sourceSession.textEdits.length > 0) {
      await tx.feedbackTextEdit.createMany({
        data: sourceSession.textEdits.map((textEdit) => ({
          sessionId: nextSession.id,
          authorId: textEdit.authorId,
          pageRoute: textEdit.pageRoute,
          pageUrl: textEdit.pageUrl,
          selector: textEdit.selector,
          targetText: textEdit.targetText,
          rectX: textEdit.rectX,
          rectY: textEdit.rectY,
          rectWidth: textEdit.rectWidth,
          rectHeight: textEdit.rectHeight,
          viewportWidth: textEdit.viewportWidth,
          viewportHeight: textEdit.viewportHeight,
          beforeText: textEdit.beforeText,
          afterText: textEdit.afterText,
          createdAt: textEdit.createdAt,
        })),
      });
    }

    if (sourceSession.textComments.length > 0) {
      await tx.feedbackTextComment.createMany({
        data: sourceSession.textComments.map((textComment) => ({
          sessionId: nextSession.id,
          authorId: textComment.authorId,
          pageRoute: textComment.pageRoute,
          pageUrl: textComment.pageUrl,
          anchorSelector: textComment.anchorSelector,
          selectedText: textComment.selectedText,
          quotePrefix: textComment.quotePrefix,
          quoteSuffix: textComment.quoteSuffix,
          startOffset: textComment.startOffset,
          endOffset: textComment.endOffset,
          rectX: textComment.rectX,
          rectY: textComment.rectY,
          rectWidth: textComment.rectWidth,
          rectHeight: textComment.rectHeight,
          viewportWidth: textComment.viewportWidth,
          viewportHeight: textComment.viewportHeight,
          body: textComment.body,
          createdAt: textComment.createdAt,
          updatedAt: textComment.updatedAt,
        })),
      });
    }

    return nextSession;
  });

  return buildFeedbackSessionSummary(fork, params.viewerId);
}

export async function loadFeedbackPageData(params: {
  pageRoute: string;
  sessionId: string;
  viewerId: string;
}): Promise<FeedbackPageData | null> {
  const session = await loadFeedbackSessionRecord(params.sessionId);
  if (!session || session.archivedAt) {
    return null;
  }

  const [comments, textComments, textEdits] = await Promise.all([
    prisma.feedbackComment.findMany({
      where: {
        sessionId: params.sessionId,
        pageRoute: params.pageRoute,
      },
      include: feedbackCommentInclude,
      orderBy: { createdAt: "asc" },
    }),
    prisma.feedbackTextComment.findMany({
      where: {
        sessionId: params.sessionId,
        pageRoute: params.pageRoute,
      },
      include: feedbackTextCommentInclude,
      orderBy: { createdAt: "asc" },
    }),
    prisma.feedbackTextEdit.findMany({
      where: {
        sessionId: params.sessionId,
        pageRoute: params.pageRoute,
      },
      include: feedbackTextEditInclude,
      orderBy: { createdAt: "asc" },
    }),
  ]);

  return {
    session: buildFeedbackSessionSummary(session, params.viewerId),
    comments: comments.map(buildFeedbackComment),
    textComments: textComments.map(buildFeedbackTextComment),
    textEdits: textEdits.map(buildFeedbackTextEdit),
  };
}

export async function loadFeedbackSessionExportData(params: {
  sessionId: string;
  viewerId: string;
}): Promise<FeedbackSessionExportData | null> {
  const session = await loadFeedbackSessionRecord(params.sessionId);
  if (!session || session.archivedAt) {
    return null;
  }

  const [comments, textComments, textEdits] = await Promise.all([
    prisma.feedbackComment.findMany({
      where: {
        sessionId: params.sessionId,
      },
      include: feedbackCommentInclude,
      orderBy: [{ pageRoute: "asc" }, { createdAt: "asc" }],
    }),
    prisma.feedbackTextComment.findMany({
      where: {
        sessionId: params.sessionId,
      },
      include: feedbackTextCommentInclude,
      orderBy: [{ pageRoute: "asc" }, { createdAt: "asc" }],
    }),
    prisma.feedbackTextEdit.findMany({
      where: {
        sessionId: params.sessionId,
      },
      include: feedbackTextEditInclude,
      orderBy: [{ pageRoute: "asc" }, { createdAt: "asc" }],
    }),
  ]);

  return {
    session: buildFeedbackSessionSummary(session, params.viewerId),
    comments: comments.map(buildFeedbackComment),
    textComments: textComments.map(buildFeedbackTextComment),
    textEdits: textEdits.map(buildFeedbackTextEdit),
  };
}

export async function createFeedbackComment(params: {
  authorId: string;
  body: string;
  pageRoute: string;
  pageUrl: string;
  rectHeight: number;
  rectWidth: number;
  rectX: number;
  rectY: number;
  selector: string;
  sessionId: string;
  targetText?: string;
  viewportHeight: number;
  viewportWidth: number;
}): Promise<FeedbackCommentRecord | null> {
  const session = await loadFeedbackSessionRecord(params.sessionId);
  if (!session || session.archivedAt) {
    return null;
  }

  await prisma.feedbackSession.update({
    where: { id: params.sessionId },
    data: { lastActiveRoute: params.pageRoute },
  });

  const comment = await prisma.feedbackComment.create({
    data: {
      sessionId: params.sessionId,
      authorId: params.authorId,
      pageRoute: params.pageRoute,
      pageUrl: params.pageUrl,
      selector: params.selector,
      targetText: params.targetText?.trim() || null,
      rectX: params.rectX,
      rectY: params.rectY,
      rectWidth: params.rectWidth,
      rectHeight: params.rectHeight,
      viewportWidth: params.viewportWidth,
      viewportHeight: params.viewportHeight,
      body: params.body.trim(),
    },
    include: feedbackCommentInclude,
  });

  return buildFeedbackComment(comment);
}

export async function createFeedbackTextEdit(params: {
  afterText: string;
  authorId: string;
  beforeText: string;
  pageRoute: string;
  pageUrl: string;
  rectHeight: number;
  rectWidth: number;
  rectX: number;
  rectY: number;
  selector: string;
  sessionId: string;
  targetText?: string;
  viewportHeight: number;
  viewportWidth: number;
}): Promise<FeedbackTextEditRecord | null> {
  const session = await loadFeedbackSessionRecord(params.sessionId);
  if (!session || session.archivedAt) {
    return null;
  }

  await prisma.feedbackSession.update({
    where: { id: params.sessionId },
    data: { lastActiveRoute: params.pageRoute },
  });

  const textEdit = await prisma.feedbackTextEdit.create({
    data: {
      sessionId: params.sessionId,
      authorId: params.authorId,
      pageRoute: params.pageRoute,
      pageUrl: params.pageUrl,
      selector: params.selector,
      targetText: params.targetText?.trim() || null,
      rectX: params.rectX,
      rectY: params.rectY,
      rectWidth: params.rectWidth,
      rectHeight: params.rectHeight,
      viewportWidth: params.viewportWidth,
      viewportHeight: params.viewportHeight,
      beforeText: params.beforeText,
      afterText: params.afterText,
    },
    include: feedbackTextEditInclude,
  });

  return buildFeedbackTextEdit(textEdit);
}

export async function createFeedbackTextComment(params: {
  anchorSelector: string;
  authorId: string;
  body: string;
  endOffset: number;
  pageRoute: string;
  pageUrl: string;
  quotePrefix: string;
  quoteSuffix: string;
  rectHeight: number;
  rectWidth: number;
  rectX: number;
  rectY: number;
  selectedText: string;
  sessionId: string;
  startOffset: number;
  viewportHeight: number;
  viewportWidth: number;
}): Promise<FeedbackTextCommentRecord | null> {
  const session = await loadFeedbackSessionRecord(params.sessionId);
  if (!session || session.archivedAt) {
    return null;
  }

  await prisma.feedbackSession.update({
    where: { id: params.sessionId },
    data: { lastActiveRoute: params.pageRoute },
  });

  const textComment = await prisma.feedbackTextComment.create({
    data: {
      sessionId: params.sessionId,
      authorId: params.authorId,
      pageRoute: params.pageRoute,
      pageUrl: params.pageUrl,
      anchorSelector: params.anchorSelector,
      selectedText: params.selectedText,
      quotePrefix: params.quotePrefix,
      quoteSuffix: params.quoteSuffix,
      startOffset: params.startOffset,
      endOffset: params.endOffset,
      rectX: params.rectX,
      rectY: params.rectY,
      rectWidth: params.rectWidth,
      rectHeight: params.rectHeight,
      viewportWidth: params.viewportWidth,
      viewportHeight: params.viewportHeight,
      body: params.body.trim(),
    },
    include: feedbackTextCommentInclude,
  });

  return buildFeedbackTextComment(textComment);
}

export async function updateFeedbackTextEdit(params: {
  afterText: string;
  id: string;
  pageRoute: string;
  pageUrl: string;
  rectHeight: number;
  rectWidth: number;
  rectX: number;
  rectY: number;
  selector: string;
  targetText?: string;
  viewerId: string;
  viewportHeight: number;
  viewportWidth: number;
}): Promise<FeedbackMutationResult<FeedbackTextEditRecord>> {
  const currentTextEdit = await prisma.feedbackTextEdit.findUnique({
    where: { id: params.id },
    select: {
      authorId: true,
      session: {
        select: {
          id: true,
        },
      },
    },
  });

  if (!currentTextEdit) {
    return { kind: "not_found" };
  }

  if (!canMutateFeedbackMark(currentTextEdit, params.viewerId)) {
    return { kind: "forbidden" };
  }

  await prisma.feedbackSession.update({
    where: { id: currentTextEdit.session.id },
    data: { lastActiveRoute: params.pageRoute },
  });

  const textEdit = await prisma.feedbackTextEdit.update({
    where: { id: params.id },
    data: {
      pageRoute: params.pageRoute,
      pageUrl: params.pageUrl,
      selector: params.selector,
      targetText: params.targetText?.trim() || null,
      rectX: params.rectX,
      rectY: params.rectY,
      rectWidth: params.rectWidth,
      rectHeight: params.rectHeight,
      viewportWidth: params.viewportWidth,
      viewportHeight: params.viewportHeight,
      afterText: params.afterText,
    },
    include: feedbackTextEditInclude,
  });

  return { kind: "success", value: buildFeedbackTextEdit(textEdit) };
}

export async function updateFeedbackComment(params: {
  body: string;
  id: string;
  viewerId: string;
}): Promise<FeedbackMutationResult<FeedbackCommentRecord>> {
  const currentComment = await prisma.feedbackComment.findUnique({
    where: { id: params.id },
    select: {
      authorId: true,
      pageRoute: true,
      session: {
        select: {
          id: true,
        },
      },
    },
  });

  if (!currentComment) {
    return { kind: "not_found" };
  }

  if (!canMutateFeedbackMark(currentComment, params.viewerId)) {
    return { kind: "forbidden" };
  }

  await prisma.feedbackSession.update({
    where: { id: currentComment.session.id },
    data: { lastActiveRoute: currentComment.pageRoute },
  });

  const comment = await prisma.feedbackComment.update({
    where: { id: params.id },
    data: { body: params.body.trim() },
    include: feedbackCommentInclude,
  });

  return { kind: "success", value: buildFeedbackComment(comment) };
}

export async function deleteFeedbackComment(params: {
  id: string;
  viewerId: string;
}): Promise<FeedbackDeleteResult> {
  const currentComment = await prisma.feedbackComment.findUnique({
    where: { id: params.id },
    select: {
      authorId: true,
      session: {
        select: {
          createdById: true,
        },
      },
    },
  });

  if (!currentComment) {
    return { kind: "not_found" };
  }

  if (!canDeleteFeedbackMark(currentComment, params.viewerId)) {
    return { kind: "forbidden" };
  }

  await prisma.feedbackComment.delete({
    where: { id: params.id },
  });

  return { kind: "success" };
}

export async function updateFeedbackTextComment(params: {
  body: string;
  id: string;
  viewerId: string;
}): Promise<FeedbackMutationResult<FeedbackTextCommentRecord>> {
  const currentTextComment = await prisma.feedbackTextComment.findUnique({
    where: { id: params.id },
    select: {
      authorId: true,
      pageRoute: true,
      session: {
        select: {
          id: true,
        },
      },
    },
  });

  if (!currentTextComment) {
    return { kind: "not_found" };
  }

  if (!canMutateFeedbackMark(currentTextComment, params.viewerId)) {
    return { kind: "forbidden" };
  }

  await prisma.feedbackSession.update({
    where: { id: currentTextComment.session.id },
    data: { lastActiveRoute: currentTextComment.pageRoute },
  });

  const textComment = await prisma.feedbackTextComment.update({
    where: { id: params.id },
    data: { body: params.body.trim() },
    include: feedbackTextCommentInclude,
  });

  return { kind: "success", value: buildFeedbackTextComment(textComment) };
}

export async function deleteFeedbackTextComment(params: {
  id: string;
  viewerId: string;
}): Promise<FeedbackDeleteResult> {
  const currentTextComment = await prisma.feedbackTextComment.findUnique({
    where: { id: params.id },
    select: {
      authorId: true,
      session: {
        select: {
          createdById: true,
        },
      },
    },
  });

  if (!currentTextComment) {
    return { kind: "not_found" };
  }

  if (!canDeleteFeedbackMark(currentTextComment, params.viewerId)) {
    return { kind: "forbidden" };
  }

  await prisma.feedbackTextComment.delete({
    where: { id: params.id },
  });

  return { kind: "success" };
}

export async function deleteFeedbackTextEdit(params: {
  id: string;
  viewerId: string;
}): Promise<FeedbackDeleteResult> {
  const currentTextEdit = await prisma.feedbackTextEdit.findUnique({
    where: { id: params.id },
    select: {
      authorId: true,
      session: {
        select: {
          createdById: true,
        },
      },
    },
  });

  if (!currentTextEdit) {
    return { kind: "not_found" };
  }

  if (!canDeleteFeedbackMark(currentTextEdit, params.viewerId)) {
    return { kind: "forbidden" };
  }

  await prisma.feedbackTextEdit.delete({
    where: { id: params.id },
  });

  return { kind: "success" };
}
