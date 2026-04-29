// @vitest-environment jsdom

import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { AgentPromptCard } from "./PromptCopyCard";

describe("AgentPromptCard", () => {
  it("points the homepage Cogs vs Clips prompt at the Cogs vs Clips markdown", () => {
    render(<AgentPromptCard />);

    expect(
      screen.getByText("Let's follow softmax.com/play_cogsvsclips.md"),
    ).toBeTruthy();
    expect(screen.queryByText("Let's follow softmax.com/play.md")).toBeNull();
  });
});
