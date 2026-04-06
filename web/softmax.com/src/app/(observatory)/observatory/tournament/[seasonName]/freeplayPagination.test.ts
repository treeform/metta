import { describe, expect, it } from "vitest";

import { getFreeplayPaginationItems } from "./freeplayPagination";

describe("getFreeplayPaginationItems", () => {
  it("shows every page when the page count is small", () => {
    expect(getFreeplayPaginationItems(2, 7)).toEqual([0, 1, 2, 3, 4, 5, 6]);
  });

  it("collapses middle pages near the start", () => {
    expect(getFreeplayPaginationItems(0, 31)).toEqual([
      0,
      1,
      2,
      3,
      "ellipsis-end",
      30,
    ]);
  });

  it("shows a centered window around the active page", () => {
    expect(getFreeplayPaginationItems(14, 31)).toEqual([
      0,
      "ellipsis-start",
      13,
      14,
      15,
      "ellipsis-end",
      30,
    ]);
  });

  it("collapses middle pages near the end", () => {
    expect(getFreeplayPaginationItems(30, 31)).toEqual([
      0,
      "ellipsis-start",
      27,
      28,
      29,
      30,
    ]);
  });
});
