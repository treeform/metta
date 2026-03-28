// @vitest-environment jsdom

import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { UniverseCard } from "./UniverseCard";

describe("UniverseCard", () => {
  it("keeps the card and content shrinkable inside narrow layouts", () => {
    const { container } = render(
      <UniverseCard title="Universe">
        <div>Child</div>
      </UniverseCard>,
    );

    expect(container.firstElementChild?.className).toContain("min-w-0");
    expect(screen.getByText("Child").parentElement?.className).toContain(
      "min-w-0",
    );
  });
});
