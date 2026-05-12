"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { apiDelete, apiGet, apiPost } from "../shared";

export type Comment = {
  id: string;
  parent_id: string | null;
  author_id: string;
  author_name: string;
  body: string;
  created_at: string;
  deleted_at: string | null;
};

export type SocialCounts = {
  comments: number;
  likes: number;
  views: number;
};

export type SocialState = {
  loading: boolean;
  counts: SocialCounts;
  liked: boolean;
  bookmarked: boolean;
  comments: Comment[];
  commentsOpen: boolean;
  toggleLike: () => void;
  toggleBookmark: () => void;
  toggleComments: () => void;
  addComment: (body: string, parentId?: string) => void;
  deleteComment: (commentId: string) => void;
};

type BackendComment = {
  id: string;
  parent_id: string | null;
  author_id: string;
  author_name: string;
  body: string;
  created_at: string;
  deleted_at: string | null;
};

type BackendSocialState = {
  like_count: number;
  view_count: number;
  comment_count: number;
  liked: boolean;
  bookmarked: boolean;
  comments: BackendComment[];
};

export function useSocialInteractions(
  postId: string,
  playerId: string,
  userName: string,
): SocialState {
  const [loading, setLoading] = useState(true);
  const [liked, setLiked] = useState(false);
  const [bookmarked, setBookmarked] = useState(false);
  const [commentsOpen, setCommentsOpen] = useState(false);
  const [comments, setComments] = useState<Comment[]>([]);
  const [counts, setCounts] = useState<SocialCounts>({
    comments: 0,
    likes: 0,
    views: 0,
  });

  useEffect(() => {
    if (!postId || postId === "no-post" || !playerId) {
      setLoading(false);
      return;
    }

    let cancelled = false;
    (async () => {
      try {
        const data = await apiGet<BackendSocialState>(
          `/v2/posts/${encodeURIComponent(postId)}/social?player_id=${encodeURIComponent(playerId)}`,
        );
        if (cancelled) return;

        setCounts({
          likes: data.like_count,
          views: data.view_count,
          comments: data.comment_count,
        });
        setLiked(data.liked);
        setBookmarked(data.bookmarked);
        setComments(
          data.comments.map((c) => ({
            id: c.id,
            parent_id: c.parent_id,
            author_id: c.author_id,
            author_name: c.author_name,
            body: c.body,
            created_at: c.created_at,
            deleted_at: c.deleted_at ?? null,
          })),
        );
      } catch {
        // Backend not available yet — keep stubs
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [postId, playerId]);

  const viewRecordedFor = useRef<string | null>(null);
  useEffect(() => {
    const key = `${postId}:${playerId}`;
    if (
      !postId ||
      postId === "no-post" ||
      !playerId ||
      viewRecordedFor.current === key
    )
      return;
    viewRecordedFor.current = key;
    apiPost(
      `/v2/posts/${encodeURIComponent(postId)}/view?player_id=${encodeURIComponent(playerId)}`,
      {},
    ).catch(() => {});
  }, [postId, playerId]);

  const toggleLike = useCallback(() => {
    setLiked((prevLiked) => {
      const newLiked = !prevLiked;
      setCounts((c) => ({ ...c, likes: c.likes + (newLiked ? 1 : -1) }));

      const path = `/v2/posts/${encodeURIComponent(postId)}/like?player_id=${encodeURIComponent(playerId)}`;
      const req = newLiked ? apiPost(path, {}) : apiDelete(path);
      req.catch(() => {
        setLiked(prevLiked);
        setCounts((c) => ({ ...c, likes: c.likes + (prevLiked ? 1 : -1) }));
      });

      return newLiked;
    });
  }, [postId, playerId]);

  const toggleBookmark = useCallback(() => {
    setBookmarked((prev) => {
      const next = !prev;
      const path = `/v2/posts/${encodeURIComponent(postId)}/bookmark?player_id=${encodeURIComponent(playerId)}`;
      const req = prev ? apiDelete(path) : apiPost(path, {});
      req.catch(() => setBookmarked(prev));
      return next;
    });
  }, [postId, playerId]);

  const toggleComments = useCallback(() => {
    setCommentsOpen((v) => !v);
  }, []);

  const addComment = useCallback(
    (body: string, parentId?: string) => {
      const optimistic: Comment = {
        id: crypto.randomUUID(),
        parent_id: parentId ?? null,
        author_id: playerId,
        author_name: userName,
        body,
        created_at: new Date().toISOString(),
        deleted_at: null,
      };
      setComments((prev) => [...prev, optimistic]);
      setCounts((c) => ({ ...c, comments: c.comments + 1 }));

      apiPost<{ id: string; author_name: string; created_at: string }>(
        `/v2/posts/${encodeURIComponent(postId)}/comments`,
        {
          player_id: playerId,
          body,
          parent_id: parentId ?? null,
        },
      )
        .then((resp) => {
          setComments((prev) =>
            prev.map((c) =>
              c.id === optimistic.id
                ? {
                    ...c,
                    id: resp.id,
                    author_name: resp.author_name,
                    created_at: resp.created_at,
                  }
                : c,
            ),
          );
        })
        .catch(() => {
          setComments((prev) => prev.filter((c) => c.id !== optimistic.id));
          setCounts((c) => ({ ...c, comments: Math.max(0, c.comments - 1) }));
        });
    },
    [postId, playerId, userName],
  );

  const deleteComment = useCallback(
    (commentId: string) => {
      setComments((prev) =>
        prev.map((c) =>
          c.id === commentId
            ? {
                ...c,
                body: "[deleted]",
                author_name: "[deleted]",
                author_id: "",
              }
            : c,
        ),
      );
      setCounts((c) => ({ ...c, comments: Math.max(0, c.comments - 1) }));

      apiDelete(
        `/v2/posts/${encodeURIComponent(postId)}/comments/${encodeURIComponent(commentId)}?player_id=${encodeURIComponent(playerId)}`,
      ).catch(() => {
        // Rollback would need the original comment — for now, leave as deleted on error
      });
    },
    [postId, playerId],
  );

  return {
    loading,
    counts,
    liked,
    bookmarked,
    comments,
    commentsOpen,
    toggleLike,
    toggleBookmark,
    toggleComments,
    addComment,
    deleteComment,
  };
}
