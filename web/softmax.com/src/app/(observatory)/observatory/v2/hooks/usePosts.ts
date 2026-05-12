"use client";

import { useCallback, useEffect, useState } from "react";

import type { PostPublic } from "@observatory/lib/api";

import { apiGet } from "../shared";
import { useAsync } from "./useAsync";

export function usePosts(limit = 50, offset = 0) {
  return useAsync<PostPublic[]>(
    () => apiGet<PostPublic[]>(`/v2/posts?limit=${limit}&offset=${offset}`),
    [limit, offset],
  );
}

export function usePostFeed(pageSize = 4) {
  const [posts, setPosts] = useState<PostPublic[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [hasMore, setHasMore] = useState(true);
  const [error, setError] = useState<Error | null>(null);

  const loadPage = useCallback(
    async (offset: number) => {
      const page = await apiGet<PostPublic[]>(
        `/v2/posts?limit=${pageSize}&offset=${offset}`,
      );
      setPosts((current) => (offset === 0 ? page : [...current, ...page]));
      setHasMore(page.length === pageSize);
    },
    [pageSize],
  );

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    setPosts([]);
    setHasMore(true);
    apiGet<PostPublic[]>(`/v2/posts?limit=${pageSize}&offset=0`)
      .then((page) => {
        if (cancelled) return;
        setPosts(page);
        setHasMore(page.length === pageSize);
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(err instanceof Error ? err : new Error(String(err)));
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [pageSize]);

  const loadMore = useCallback(async () => {
    if (loading || loadingMore || !hasMore) return;
    setLoadingMore(true);
    setError(null);
    try {
      await loadPage(posts.length);
    } catch (err: unknown) {
      setError(err instanceof Error ? err : new Error(String(err)));
    } finally {
      setLoadingMore(false);
    }
  }, [hasMore, loadPage, loading, loadingMore, posts.length]);

  return { posts, loading, loadingMore, hasMore, error, loadMore };
}
