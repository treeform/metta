"use client";

import type { PostPublic } from "@observatory/lib/api";

import { apiGet } from "../shared";
import { useAsync } from "./useAsync";

export function usePosts(limit = 50, offset = 0) {
  return useAsync<PostPublic[]>(
    () => apiGet<PostPublic[]>(`/v2/posts?limit=${limit}&offset=${offset}`),
    [limit, offset],
  );
}
