"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { apiDelete, apiGet, apiPost } from "../shared";

export function postIdForDivision(divisionId: string): string {
  return `division:${divisionId}`;
}

export type Comment = {
  id: string;
  parent_id: string | null;
  author_id: string;
  author_name: string;
  body: string;
  created_at: string;
  deleted_at: string | null;
};

type SocialState = {
  like_count: number;
  view_count: number;
  comment_count: number;
  liked: boolean;
  bookmarked: boolean;
  comments: Comment[];
};

export type SocialInteractions = {
  loading: boolean;
  likeCount: number;
  viewCount: number;
  commentCount: number;
  liked: boolean;
  bookmarked: boolean;
  comments: Comment[];
  toggleLike: () => void;
  toggleBookmark: () => void;
  addComment: (body: string, parentId?: string) => Promise<void>;
  deleteComment: (commentId: string) => Promise<void>;
};

export function useSocialInteractions(
  postId: string | null,
  playerId: string | null,
): SocialInteractions {
  const [loading, setLoading] = useState(true);
  const [state, setState] = useState<SocialState>({
    like_count: 0,
    view_count: 0,
    comment_count: 0,
    liked: false,
    bookmarked: false,
    comments: [],
  });

  const viewRecordedFor = useRef<string | null>(null);

  useEffect(() => {
    if (!postId || !playerId) {
      setLoading(false);
      return;
    }

    let cancelled = false;
    setLoading(true);

    apiGet<SocialState>(
      `/v2/posts/${encodeURIComponent(postId)}/social?player_id=${encodeURIComponent(playerId)}`,
    )
      .then((data) => {
        if (!cancelled) setState(data);
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [postId, playerId]);

  useEffect(() => {
    if (!postId || !playerId || viewRecordedFor.current === postId) return;
    viewRecordedFor.current = postId;
    apiPost(
      `/v2/posts/${encodeURIComponent(postId)}/view?player_id=${encodeURIComponent(playerId)}`,
      {},
    ).catch(() => {});
  }, [postId, playerId]);

  const toggleLike = useCallback(() => {
    if (!postId || !playerId) return;
    setState((s) => {
      const wasLiked = s.liked;
      const path = `/v2/posts/${encodeURIComponent(postId)}/like?player_id=${encodeURIComponent(playerId)}`;
      const request = wasLiked ? apiDelete(path) : apiPost(path, {});
      request.catch(() => {
        setState((prev) => ({
          ...prev,
          liked: wasLiked,
          like_count: prev.like_count + (wasLiked ? 1 : -1),
        }));
      });
      return {
        ...s,
        liked: !wasLiked,
        like_count: s.like_count + (wasLiked ? -1 : 1),
      };
    });
  }, [postId, playerId]);

  const toggleBookmark = useCallback(() => {
    if (!postId || !playerId) return;
    setState((s) => {
      const wasBookmarked = s.bookmarked;
      const path = `/v2/posts/${encodeURIComponent(postId)}/bookmark?player_id=${encodeURIComponent(playerId)}`;
      const request = wasBookmarked ? apiDelete(path) : apiPost(path, {});
      request.catch(() => {
        setState((prev) => ({ ...prev, bookmarked: wasBookmarked }));
      });
      return { ...s, bookmarked: !wasBookmarked };
    });
  }, [postId, playerId]);

  const addComment = useCallback(
    async (body: string, parentId?: string) => {
      if (!postId || !playerId) return;
      const comment = await apiPost<Comment>(
        `/v2/posts/${encodeURIComponent(postId)}/comments`,
        { player_id: playerId, body, parent_id: parentId ?? null },
      );
      setState((s) => ({
        ...s,
        comments: [...s.comments, comment],
        comment_count: s.comment_count + 1,
      }));
    },
    [postId, playerId],
  );

  const deleteComment = useCallback(
    async (commentId: string) => {
      if (!postId || !playerId) return;
      await apiDelete(
        `/v2/posts/${encodeURIComponent(postId)}/comments/${encodeURIComponent(commentId)}?player_id=${encodeURIComponent(playerId)}`,
      );
      setState((s) => ({
        ...s,
        comments: s.comments.filter((c) => c.id !== commentId),
        comment_count: Math.max(0, s.comment_count - 1),
      }));
    },
    [postId, playerId],
  );

  return {
    loading,
    likeCount: state.like_count,
    viewCount: state.view_count,
    commentCount: state.comment_count,
    liked: state.liked,
    bookmarked: state.bookmarked,
    comments: state.comments,
    toggleLike,
    toggleBookmark,
    addComment,
    deleteComment,
  };
}
