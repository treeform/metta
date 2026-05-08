"use client";
import {
  createContext,
  FC,
  PropsWithChildren,
  useCallback,
  useEffect,
  useMemo,
  useState,
} from "react";

import { addEntries } from "@observatory/lib/debug/request-log";
import { Repo } from "@observatory/lib/repo";

const ACT_AS_EXTERNAL_KEY = "act-as-external";
const COOKIE_MAX_AGE = 60 * 60 * 24 * 30; // 30 days

function readActAsExternal(): boolean {
  if (typeof window === "undefined") return false;
  return localStorage.getItem(ACT_AS_EXTERNAL_KEY) === "true";
}

function writeActAsExternal(value: boolean): void {
  if (value) {
    localStorage.setItem(ACT_AS_EXTERNAL_KEY, "true");
    document.cookie = `${ACT_AS_EXTERNAL_KEY}=true; path=/observatory; max-age=${COOKIE_MAX_AGE}`;
  } else {
    localStorage.removeItem(ACT_AS_EXTERNAL_KEY);
    document.cookie = `${ACT_AS_EXTERNAL_KEY}=; path=/observatory; max-age=0`;
  }
}

export const AppContext = createContext<{
  repo: Repo;
  apiBaseUrl: string;
  userName: string | null;
  isSoftmaxTeamMember: boolean;
  isActuallySoftmaxTeamMember: boolean;
  isSoftmaxAdmin: boolean;
  isActuallySoftmaxAdmin: boolean;
  actAsExternal: boolean;
  toggleActAsExternal: () => void;
}>({
  repo: new Repo(),
  apiBaseUrl: "http://localhost:8000",
  userName: null,
  isSoftmaxTeamMember: false,
  isActuallySoftmaxTeamMember: false,
  isSoftmaxAdmin: false,
  isActuallySoftmaxAdmin: false,
  actAsExternal: false,
  toggleActAsExternal: () => {},
});

export const AppProvider: FC<
  PropsWithChildren<{
    apiBaseUrl: string;
    userName: string | null;
    isSoftmaxTeamMember: boolean;
    isSoftmaxAdmin: boolean;
  }>
> = ({
  children,
  apiBaseUrl,
  userName,
  isSoftmaxTeamMember: isActuallySoftmaxTeamMember,
  isSoftmaxAdmin: isActuallySoftmaxAdmin,
}) => {
  const [actAsExternal, setActAsExternal] = useState(false);

  useEffect(() => {
    setActAsExternal(readActAsExternal());
  }, []);

  const onRequest = useCallback(
    (entry: import("@observatory/lib/repo").RequestLogEntry) =>
      addEntries([entry]),
    [],
  );
  const repo = useMemo(
    () => new Repo(apiBaseUrl, null, onRequest, actAsExternal),
    [apiBaseUrl, onRequest, actAsExternal],
  );

  const toggleActAsExternal = useCallback(() => {
    setActAsExternal((v) => {
      const next = !v;
      writeActAsExternal(next);
      return next;
    });
  }, []);

  const isSoftmaxTeamMember = isActuallySoftmaxTeamMember && !actAsExternal;
  const isSoftmaxAdmin = isActuallySoftmaxAdmin && !actAsExternal;

  return (
    <AppContext
      value={{
        repo,
        apiBaseUrl,
        userName,
        isSoftmaxTeamMember,
        isActuallySoftmaxTeamMember,
        isSoftmaxAdmin,
        isActuallySoftmaxAdmin,
        actAsExternal,
        toggleActAsExternal,
      }}
    >
      {children}
    </AppContext>
  );
};
