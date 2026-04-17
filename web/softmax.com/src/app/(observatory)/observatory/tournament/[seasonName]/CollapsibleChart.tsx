"use client";

import { type FC, type ReactNode, useState } from "react";

export const CollapsibleChart: FC<{ children: ReactNode }> = ({ children }) => {
  const [open, setOpen] = useState(false);

  return (
    <div>
      {/* Toggle — visible only below md */}
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="text-foreground-subtle hover:text-foreground border-border w-full cursor-pointer border-t pt-3 text-left text-sm font-semibold md:hidden"
      >
        {open ? "Performance chart ▾" : "Show performance chart ▸"}
      </button>
      {/* Chart — always visible at md+, toggled on mobile */}
      <div
        className={`mt-2 md:mt-0 md:!block ${open ? "" : "hidden md:block"}`}
      >
        {children}
      </div>
    </div>
  );
};
