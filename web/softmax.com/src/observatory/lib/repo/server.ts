import "server-only";

import { cookies } from "next/headers";
import { cache } from "react";

import {
  getActAsExternal,
  getApiHeadersFromSession,
} from "@/observatory/auth/server";
import { config, isDevMode } from "@observatory/config";
import {
  OUTAGE_COOKIE_NAME,
  setOutageSimulated,
} from "@observatory/lib/debug/simulate-outage";

import { Repo, RequestLogEntry } from "./";

const getServerRequestLog = cache((): RequestLogEntry[] => []);

export type ObservatoryViewer = Awaited<ReturnType<Repo["whoami"]>>;

export async function getRepo(): Promise<Repo> {
  const actAsExternal = await getActAsExternal();
  const authHeaders = await getApiHeadersFromSession({ actAsExternal });
  if (isDevMode()) {
    const cookieStore = await cookies();
    setOutageSimulated(cookieStore.has(OUTAGE_COOKIE_NAME));
  }
  const log = getServerRequestLog();
  return new Repo(config.apiBaseUrl, authHeaders, (entry) => log.push(entry));
}

export const getObservatoryViewer = cache(
  async (): Promise<ObservatoryViewer> => {
    const repo = await getRepo();
    return repo.whoami();
  },
);

export const getActualObservatoryViewer = cache(
  async (): Promise<ObservatoryViewer> => {
    const authHeaders = await getApiHeadersFromSession();
    return new Repo(config.apiBaseUrl, authHeaders).whoami();
  },
);

/**
 * Drain accumulated server-side request log entries.
 * Returns and clears entries that have accumulated since the last drain.
 */
export function drainServerRequests(): RequestLogEntry[] {
  const log = getServerRequestLog();
  if (log.length === 0) return [];
  const entries = [...log];
  log.length = 0;
  return entries;
}
