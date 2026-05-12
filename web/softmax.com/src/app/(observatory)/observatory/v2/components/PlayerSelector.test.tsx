// @vitest-environment jsdom

import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { PlayerResponse } from "@observatory/lib/api";

import { PlayerSelector } from "./PlayerSelector";

describe("PlayerSelector", () => {
  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("shows players and default controls without policy inventory", async () => {
    const ada = {
      id: "player_ada",
      name: "Ada",
      is_default: true,
      created_at: "2026-04-23T10:00:00Z",
    } as unknown as PlayerResponse;
    const turing = {
      id: "player_turing",
      name: "Turing",
      is_default: false,
      created_at: "2026-04-23T11:00:00Z",
    } as unknown as PlayerResponse;
    const updatedTuring = { ...turing, is_default: true };
    const onDefaultChanged = vi.fn();
    const onOpenPlayer = vi.fn();
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        return new Response(JSON.stringify(updatedTuring), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }),
    );

    render(
      <PlayerSelector
        players={[ada, turing]}
        selectedPlayer={ada}
        onSelectPlayer={vi.fn()}
        onOpenPlayer={onOpenPlayer}
        onPlayerCreated={vi.fn()}
        onDefaultChanged={onDefaultChanged}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Player: Ada" }));

    expect(screen.getByText("My players")).toBeTruthy();
    expect(screen.queryByText("Uploaded policies")).toBeNull();
    expect(screen.queryByText("uploaded policy")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Make default" }));

    await waitFor(() =>
      expect(onDefaultChanged).toHaveBeenCalledWith(updatedTuring),
    );
    expect(fetch).toHaveBeenCalledWith(
      "/api/observatory/players/player_turing/default",
      expect.objectContaining({ method: "POST" }),
    );

    fireEvent.click(screen.getByRole("button", { name: "View profile" }));
    expect(onOpenPlayer).toHaveBeenCalledWith("player_ada");
    expect(screen.queryByRole("button", { name: /Add Player/i })).toBeNull();
  });

  it("renders create errors once", async () => {
    const ada = {
      id: "player_ada",
      name: "Ada",
      is_default: true,
      created_at: "2026-04-23T10:00:00Z",
    } as unknown as PlayerResponse;
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        return new Response(
          JSON.stringify({ detail: "Users are limited to 2 active players" }),
          {
            status: 400,
            headers: { "Content-Type": "application/json" },
          },
        );
      }),
    );

    render(
      <PlayerSelector
        players={[ada]}
        selectedPlayer={ada}
        onSelectPlayer={vi.fn()}
        onPlayerCreated={vi.fn()}
        onDefaultChanged={vi.fn()}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Player: Ada" }));
    fireEvent.click(screen.getByRole("button", { name: /Add Player/i }));
    fireEvent.change(screen.getByPlaceholderText("Player name"), {
      target: { value: "Grace" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));

    await waitFor(() =>
      expect(
        screen.getAllByText("Users are limited to 2 active players"),
      ).toHaveLength(1),
    );
  });
});
