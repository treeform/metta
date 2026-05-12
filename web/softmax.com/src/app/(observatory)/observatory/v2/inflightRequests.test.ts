import { afterEach, describe, expect, it, vi } from "vitest";

import { clearInFlightGets, coalesceInFlightGet } from "./inflightRequests";

function pendingFetcher() {
  const resolvers: Array<(value: string) => void> = [];
  const fetcher = vi.fn(
    () =>
      new Promise<string>((resolve) => {
        resolvers.push(resolve);
      }),
  );
  return { fetcher, resolvers };
}

describe("coalesceInFlightGet", () => {
  afterEach(() => {
    clearInFlightGets();
    vi.restoreAllMocks();
  });

  it("shares an identical pending request", async () => {
    const { fetcher, resolvers } = pendingFetcher();

    const first = coalesceInFlightGet("same-key", fetcher);
    const second = coalesceInFlightGet("same-key", fetcher);

    expect(second).toBe(first);
    expect(fetcher).toHaveBeenCalledTimes(1);

    resolvers[0]("done");
    await expect(first).resolves.toBe("done");
  });

  it("does not reuse a settled request", async () => {
    const fetcher = vi.fn().mockResolvedValue("done");

    await expect(coalesceInFlightGet("same-key", fetcher)).resolves.toBe(
      "done",
    );
    await expect(coalesceInFlightGet("same-key", fetcher)).resolves.toBe(
      "done",
    );

    expect(fetcher).toHaveBeenCalledTimes(2);
  });

  it("clears pending requests without older requests deleting newer ones", async () => {
    const { fetcher, resolvers } = pendingFetcher();

    const first = coalesceInFlightGet("same-key", fetcher);
    clearInFlightGets();
    const second = coalesceInFlightGet("same-key", fetcher);

    expect(second).not.toBe(first);
    expect(fetcher).toHaveBeenCalledTimes(2);

    resolvers[0]("old-done");
    await expect(first).resolves.toBe("old-done");

    const third = coalesceInFlightGet("same-key", fetcher);
    expect(third).toBe(second);
    expect(fetcher).toHaveBeenCalledTimes(2);

    resolvers[1]("new-done");
    await expect(second).resolves.toBe("new-done");
  });
});
