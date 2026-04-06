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
}) {
  const searchPolicyVersions =
    props?.searchPolicyVersions ??
    vi.fn().mockResolvedValue({ entries: [], total_count: 0 });

  return {
    searchPolicyVersions,
    ...render(
      <AppContext.Provider
        value={{
          repo: {
            searchPolicyVersions,
          } as never,
          apiBaseUrl: "https://api.example.com",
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
});
