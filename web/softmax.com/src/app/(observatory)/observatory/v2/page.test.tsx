// @vitest-environment jsdom

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AppContext } from "@observatory-app/AppContext";

import ObservatoryV2Page from "./page";

vi.mock("./V2Explorer", () => ({
  V2Explorer: () => <div>V2 Explorer Content</div>,
}));

describe("/observatory/v2 page", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it("renders for non-Softmax users", () => {
    render(
      <AppContext.Provider
        value={{
          repo: {} as never,
          apiBaseUrl: "https://api.example.com",
          userName: "Test User",
          isSoftmaxTeamMember: false,
          isActuallySoftmaxTeamMember: false,
          isSoftmaxAdmin: false,
          isActuallySoftmaxAdmin: false,
          actAsExternal: false,
          toggleActAsExternal: vi.fn(),
        }}
      >
        <ObservatoryV2Page />
      </AppContext.Provider>,
    );

    expect(screen.getByText("V2 Explorer Content")).toBeTruthy();
    expect(screen.queryByText("Access Restricted")).toBeNull();
  });
});
