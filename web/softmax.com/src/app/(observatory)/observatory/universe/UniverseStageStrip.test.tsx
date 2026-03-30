// @vitest-environment jsdom

import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { UniverseStageStrip } from "./UniverseStageStrip";

describe("UniverseStageStrip", () => {
  it("keeps stage cards aligned to their own content height", () => {
    const { container } = render(
      <UniverseStageStrip>
        <div>Short</div>
        <div>Taller card</div>
      </UniverseStageStrip>,
    );

    expect(container.firstElementChild?.className).toContain("items-start");
  });
});
