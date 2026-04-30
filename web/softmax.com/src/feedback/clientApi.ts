"use client";

import type {
  FeedbackCommentRecord,
  FeedbackPageData,
  FeedbackSessionExportData,
  FeedbackSessionSummary,
  FeedbackTextCommentRecord,
  FeedbackTextEditRecord,
  FeedbackViewerStatus,
} from "./types";

export type FeedbackApiResult<T> =
  | { data: T; error: null }
  | { data: null; error: string };

async function readFeedbackJson<T>(
  response: Response,
): Promise<FeedbackApiResult<T>> {
  const payload = (await response.json()) as { error?: string } & T;
  if (!response.ok) {
    return {
      data: null,
      error: payload.error ?? `Feedback request failed (${response.status})`,
    };
  }

  return { data: payload, error: null };
}

export async function fetchFeedbackViewer(): Promise<
  FeedbackApiResult<FeedbackViewerStatus>
> {
  const response = await fetch("/api/feedback/viewer", {
    cache: "no-store",
  });
  return readFeedbackJson<FeedbackViewerStatus>(response);
}

export async function fetchFeedbackPage(
  sessionId: string,
  pageRoute: string,
): Promise<FeedbackApiResult<FeedbackPageData>> {
  const response = await fetch(
    `/api/feedback/sessions/${sessionId}/page?pageRoute=${encodeURIComponent(pageRoute)}`,
    { cache: "no-store" },
  );
  const payload = await readFeedbackJson<{ page: FeedbackPageData }>(response);
  if (payload.error || !payload.data) {
    return payload;
  }

  return { data: payload.data.page, error: null };
}

export async function fetchFeedbackSessionExport(
  sessionId: string,
): Promise<FeedbackApiResult<FeedbackSessionExportData>> {
  const response = await fetch(`/api/feedback/sessions/${sessionId}/export`, {
    cache: "no-store",
  });
  const payload = await readFeedbackJson<{
    sessionExport: FeedbackSessionExportData;
  }>(response);
  if (payload.error || !payload.data) {
    return payload;
  }

  return { data: payload.data.sessionExport, error: null };
}

export async function patchFeedbackSession(
  sessionId: string,
  body: { lastActiveRoute?: string; name?: string },
): Promise<FeedbackApiResult<FeedbackSessionSummary>> {
  const response = await fetch(`/api/feedback/sessions/${sessionId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const payload = await readFeedbackJson<{ session: FeedbackSessionSummary }>(
    response,
  );
  if (payload.error || !payload.data) {
    return payload;
  }

  return { data: payload.data.session, error: null };
}

export async function forkFeedbackSession(
  sessionId: string,
): Promise<FeedbackApiResult<FeedbackSessionSummary>> {
  const response = await fetch(`/api/feedback/sessions/${sessionId}/fork`, {
    method: "POST",
  });
  const payload = await readFeedbackJson<{ session: FeedbackSessionSummary }>(
    response,
  );
  if (payload.error || !payload.data) {
    return payload;
  }

  return { data: payload.data.session, error: null };
}

export async function createFeedbackComment(
  body: Record<string, unknown>,
): Promise<FeedbackApiResult<FeedbackCommentRecord>> {
  const response = await fetch("/api/feedback/comments", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const payload = await readFeedbackJson<{ comment: FeedbackCommentRecord }>(
    response,
  );
  if (payload.error || !payload.data) {
    return payload;
  }

  return { data: payload.data.comment, error: null };
}

export async function updateFeedbackComment(
  commentId: string,
  body: string,
): Promise<FeedbackApiResult<FeedbackCommentRecord>> {
  const response = await fetch(`/api/feedback/comments/${commentId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ body }),
  });
  const payload = await readFeedbackJson<{ comment: FeedbackCommentRecord }>(
    response,
  );
  if (payload.error || !payload.data) {
    return payload;
  }

  return { data: payload.data.comment, error: null };
}

export async function deleteFeedbackComment(
  commentId: string,
): Promise<FeedbackApiResult<null>> {
  const response = await fetch(`/api/feedback/comments/${commentId}`, {
    method: "DELETE",
  });

  if (!response.ok) {
    return readFeedbackJson<null>(response);
  }

  return { data: null, error: null };
}

export async function createFeedbackTextEdit(
  body: Record<string, unknown>,
): Promise<FeedbackApiResult<FeedbackTextEditRecord>> {
  const response = await fetch("/api/feedback/text-edits", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const payload = await readFeedbackJson<{ textEdit: FeedbackTextEditRecord }>(
    response,
  );
  if (payload.error || !payload.data) {
    return payload;
  }

  return { data: payload.data.textEdit, error: null };
}

export async function updateFeedbackTextEdit(
  textEditId: string,
  body: Record<string, unknown>,
): Promise<FeedbackApiResult<FeedbackTextEditRecord>> {
  const response = await fetch(`/api/feedback/text-edits/${textEditId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const payload = await readFeedbackJson<{ textEdit: FeedbackTextEditRecord }>(
    response,
  );
  if (payload.error || !payload.data) {
    return payload;
  }

  return { data: payload.data.textEdit, error: null };
}

export async function deleteFeedbackTextEdit(
  textEditId: string,
): Promise<FeedbackApiResult<null>> {
  const response = await fetch(`/api/feedback/text-edits/${textEditId}`, {
    method: "DELETE",
  });

  if (!response.ok) {
    return readFeedbackJson<null>(response);
  }

  return { data: null, error: null };
}

export async function createFeedbackTextComment(
  body: Record<string, unknown>,
): Promise<FeedbackApiResult<FeedbackTextCommentRecord>> {
  const response = await fetch("/api/feedback/text-comments", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const payload = await readFeedbackJson<{
    textComment: FeedbackTextCommentRecord;
  }>(response);
  if (payload.error || !payload.data) {
    return payload;
  }

  return { data: payload.data.textComment, error: null };
}

export async function updateFeedbackTextComment(
  textCommentId: string,
  body: string,
): Promise<FeedbackApiResult<FeedbackTextCommentRecord>> {
  const response = await fetch(`/api/feedback/text-comments/${textCommentId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ body }),
  });
  const payload = await readFeedbackJson<{
    textComment: FeedbackTextCommentRecord;
  }>(response);
  if (payload.error || !payload.data) {
    return payload;
  }

  return { data: payload.data.textComment, error: null };
}

export async function deleteFeedbackTextComment(
  textCommentId: string,
): Promise<FeedbackApiResult<null>> {
  const response = await fetch(`/api/feedback/text-comments/${textCommentId}`, {
    method: "DELETE",
  });

  if (!response.ok) {
    return readFeedbackJson<null>(response);
  }

  return { data: null, error: null };
}
