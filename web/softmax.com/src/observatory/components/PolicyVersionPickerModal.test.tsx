// @vitest-environment jsdom

import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AppContext } from "@observatory-app/AppContext";
import type { PolicyVersionRow } from "@observatory/lib/api";

import { PolicyVersionPickerModal } from "./PolicyVersionPickerModal";

function makePolicyVersion(
  id: string,
  name: string,
  version: number,
): PolicyVersionRow {
  return {
    id,
    policy_id: `policy-${id}`,
    name,
    version,
    created_at: "2026-04-06T00:00:00Z",
    policy_created_at: "2026-04-01T00:00:00Z",
    tags: {},
    attributes: {},
    internal_id: null,
    s3_path: null,
    user_id: "user@example.com",
    user: null,
  };
}

function renderPicker(props?: {
  value?: PolicyVersionRow | null;
  onChange?: (value: PolicyVersionRow | null) => void;
  searchPolicyVersions?: ReturnType<typeof vi.fn>;
  getVersionsForPolicy?: ReturnType<typeof vi.fn>;
  playerScope?: { playerId: string; includeUnbound?: boolean };
  allowInternalCrossUserSearch?: boolean;
}) {
  const searchPolicyVersions =
    props?.searchPolicyVersions ??
    vi.fn().mockResolvedValue({ entries: [], total_count: 0 });
  const getVersionsForPolicy =
    props?.getVersionsForPolicy ??
    vi.fn().mockResolvedValue({ entries: [], total_count: 0 });

  return {
    searchPolicyVersions,
    getVersionsForPolicy,
    ...render(
      <AppContext.Provider
        value={{
          repo: {
            searchPolicyVersions,
            getVersionsForPolicy,
          } as never,
          apiBaseUrl: "https://api.example.com",
          userName: "Test User",
          isSoftmaxTeamMember: true,
          isActuallySoftmaxTeamMember: true,
          isSoftmaxAdmin: false,
          isActuallySoftmaxAdmin: false,
          actAsExternal: false,
          toggleActAsExternal: vi.fn(),
        }}
      >
        <PolicyVersionPickerModal
          instanceId="policy-picker"
          value={props?.value ?? null}
          onChange={props?.onChange ?? vi.fn()}
          playerScope={props?.playerScope}
          allowInternalCrossUserSearch={props?.allowInternalCrossUserSearch}
        />
      </AppContext.Provider>,
    ),
  };
}

describe("PolicyVersionPickerModal", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.useRealTimers();
  });

  it("searches and selects a policy version from the shared modal", async () => {
    const recent = makePolicyVersion("pv-recent", "recent", 1);
    const exact = makePolicyVersion("pv-exact", "needle", 3);
    const onChange = vi.fn();
    const searchPolicyVersions = vi
      .fn()
      .mockResolvedValueOnce({ entries: [recent], total_count: 1 })
      .mockResolvedValueOnce({ entries: [exact], total_count: 1 });

    renderPicker({ onChange, searchPolicyVersions });

    fireEvent.click(screen.getByRole("button", { name: /search policies/i }));

    await act(async () => {
      vi.advanceTimersByTime(250);
      await Promise.resolve();
    });

    expect(searchPolicyVersions).toHaveBeenNthCalledWith(1, {
      q: "",
      limit: 20,
      latest_per_policy: true,
      mine: true,
    });
    expect(screen.getByText("recent:v1")).toBeTruthy();

    fireEvent.change(screen.getByPlaceholderText("Search policies..."), {
      target: { value: "needle:v3" },
    });

    await act(async () => {
      vi.advanceTimersByTime(250);
      await Promise.resolve();
    });

    expect(searchPolicyVersions).toHaveBeenNthCalledWith(2, {
      q: "needle:v3",
      limit: 20,
      latest_per_policy: false,
      mine: true,
    });

    fireEvent.click(screen.getByText("needle:v3"));

    expect(onChange).toHaveBeenCalledWith(exact);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("clears the current selection", () => {
    const onChange = vi.fn();

    renderPicker({
      value: makePolicyVersion("pv-clear", "needle", 4),
      onChange,
    });

    fireEvent.click(screen.getByRole("button", { name: "Clear" }));

    expect(onChange).toHaveBeenCalledWith(null);
  });

  it("loads all versions for a policy from the see versions action", async () => {
    const latest = makePolicyVersion("pv-latest", "needle", 3);
    const older = makePolicyVersion("pv-older", "needle", 2);
    const getVersionsForPolicy = vi
      .fn()
      .mockResolvedValue({ entries: [latest, older], total_count: 2 });

    renderPicker({
      searchPolicyVersions: vi
        .fn()
        .mockResolvedValue({ entries: [latest], total_count: 1 }),
      getVersionsForPolicy,
    });

    fireEvent.click(screen.getByRole("button", { name: /search policies/i }));

    await act(async () => {
      vi.advanceTimersByTime(250);
      await Promise.resolve();
    });

    fireEvent.click(screen.getByRole("button", { name: "See versions" }));

    await act(async () => {
      await Promise.resolve();
    });

    expect(getVersionsForPolicy).toHaveBeenCalledWith("policy-pv-latest", {
      limit: 50,
      mine: true,
    });
    expect(screen.getByText("needle:v2")).toBeTruthy();
  });

  it("scopes searches and version expansion to the selected player when provided", async () => {
    const latest = makePolicyVersion("pv-latest", "needle", 3);
    const older = makePolicyVersion("pv-older", "needle", 2);
    const searchPolicyVersions = vi
      .fn()
      .mockResolvedValue({ entries: [latest], total_count: 1 });
    const getVersionsForPolicy = vi
      .fn()
      .mockResolvedValue({ entries: [latest, older], total_count: 2 });

    renderPicker({
      searchPolicyVersions,
      getVersionsForPolicy,
      playerScope: { playerId: "ply_selected", includeUnbound: true },
    });

    fireEvent.click(screen.getByRole("button", { name: /search policies/i }));

    await act(async () => {
      vi.advanceTimersByTime(250);
      await Promise.resolve();
    });

    expect(searchPolicyVersions).toHaveBeenLastCalledWith({
      q: "",
      limit: 20,
      latest_per_policy: true,
      mine: true,
      player_id: "ply_selected",
      include_unbound_player: true,
    });

    fireEvent.click(screen.getByRole("button", { name: "See versions" }));

    await act(async () => {
      await Promise.resolve();
    });

    expect(getVersionsForPolicy).toHaveBeenCalledWith("policy-pv-latest", {
      limit: 50,
      mine: true,
      player_id: "ply_selected",
      include_unbound_player: true,
    });
  });

  it("can search across users when own-policy scoping is disabled", async () => {
    const latest = makePolicyVersion("pv-latest", "needle", 3);
    const searchPolicyVersions = vi
      .fn()
      .mockResolvedValue({ entries: [latest], total_count: 1 });
    const getVersionsForPolicy = vi.fn();

    render(
      <AppContext.Provider
        value={{
          repo: {
            searchPolicyVersions,
            getVersionsForPolicy,
          } as never,
          apiBaseUrl: "https://api.example.com",
          userName: "Test User",
          isSoftmaxTeamMember: true,
          isActuallySoftmaxTeamMember: true,
          isSoftmaxAdmin: false,
          isActuallySoftmaxAdmin: false,
          actAsExternal: false,
          toggleActAsExternal: vi.fn(),
        }}
      >
        <PolicyVersionPickerModal
          instanceId="policy-picker"
          value={null}
          onChange={vi.fn()}
          mineOnly={false}
        />
      </AppContext.Provider>,
    );

    fireEvent.click(screen.getByRole("button", { name: /search policies/i }));

    await act(async () => {
      vi.advanceTimersByTime(250);
      await Promise.resolve();
    });

    expect(searchPolicyVersions).toHaveBeenLastCalledWith({
      q: "",
      limit: 20,
      latest_per_policy: true,
    });
  });

  it("shows the internal cross-user toggle inside the dialog and disables player scoping when enabled", async () => {
    const latest = makePolicyVersion("pv-latest", "needle", 3);
    const searchPolicyVersions = vi
      .fn()
      .mockResolvedValue({ entries: [latest], total_count: 1 });

    renderPicker({
      searchPolicyVersions,
      playerScope: { playerId: "ply_selected", includeUnbound: true },
      allowInternalCrossUserSearch: true,
    });

    fireEvent.click(screen.getByRole("button", { name: /search policies/i }));

    await act(async () => {
      vi.advanceTimersByTime(250);
      await Promise.resolve();
    });

    fireEvent.click(
      screen.getByLabelText(/search policies uploaded by other users/i),
    );

    await act(async () => {
      vi.advanceTimersByTime(250);
      await Promise.resolve();
    });

    expect(screen.getByText("Internal only")).toBeTruthy();
    expect(searchPolicyVersions).toHaveBeenLastCalledWith({
      q: "",
      limit: 20,
      latest_per_policy: true,
    });
  });
});
