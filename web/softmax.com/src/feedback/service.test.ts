import { describe, expect, it, vi } from "vitest";

vi.mock("server-only", () => ({}));

import {
  summarizeFeedbackSessionPages,
  summarizeFeedbackSessionPeople,
} from "./service";

describe("summarizeFeedbackSessionPages", () => {
  it("groups routes and sorts by activity count then recency", () => {
    const pages = summarizeFeedbackSessionPages({
      comments: [
        {
          pageRoute: "/about",
          createdAt: new Date("2026-04-21T10:00:00.000Z"),
        },
        {
          pageRoute: "/about",
          createdAt: new Date("2026-04-21T12:00:00.000Z"),
        },
      ],
      textComments: [
        {
          pageRoute: "/about",
          createdAt: new Date("2026-04-21T15:00:00.000Z"),
        },
      ],
      textEdits: [
        {
          pageRoute: "/",
          createdAt: new Date("2026-04-21T13:00:00.000Z"),
        },
        {
          pageRoute: "/about",
          createdAt: new Date("2026-04-21T11:00:00.000Z"),
        },
        {
          pageRoute: "/mission",
          createdAt: new Date("2026-04-21T14:00:00.000Z"),
        },
      ],
    });

    expect(pages).toEqual([
      {
        pageRoute: "/about",
        entryCount: 4,
        updatedAt: "2026-04-21T15:00:00.000Z",
      },
      {
        pageRoute: "/mission",
        entryCount: 1,
        updatedAt: "2026-04-21T14:00:00.000Z",
      },
      {
        pageRoute: "/",
        entryCount: 1,
        updatedAt: "2026-04-21T13:00:00.000Z",
      },
    ]);
  });
});

describe("summarizeFeedbackSessionPeople", () => {
  it("groups marks by author and sorts by mark count", () => {
    const people = summarizeFeedbackSessionPeople({
      comments: [
        {
          author: {
            id: "u_1",
            name: "Yatharth Bhatia",
            email: "yatharth@softmax.com",
          },
        },
        {
          author: {
            id: "u_2",
            name: "Ada Lovelace",
            email: "ada@softmax.com",
          },
        },
      ],
      textComments: [
        {
          author: {
            id: "u_2",
            name: "Ada Lovelace",
            email: "ada@softmax.com",
          },
        },
      ],
      textEdits: [
        {
          author: {
            id: "u_2",
            name: "Ada Lovelace",
            email: "ada@softmax.com",
          },
        },
        {
          author: {
            id: "u_1",
            name: "Yatharth Bhatia",
            email: "yatharth@softmax.com",
          },
        },
      ],
    });

    expect(people).toEqual([
      {
        actor: {
          id: "u_2",
          name: "Ada Lovelace",
          email: "ada@softmax.com",
        },
        markCount: 3,
      },
      {
        actor: {
          id: "u_1",
          name: "Yatharth Bhatia",
          email: "yatharth@softmax.com",
        },
        markCount: 2,
      },
    ]);
  });
});
