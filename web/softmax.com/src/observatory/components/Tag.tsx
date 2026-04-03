import { FC, PropsWithChildren } from "react";

export const Tag: FC<PropsWithChildren> = ({ children }) => {
  return (
    <span className="rounded border border-[var(--accent)] bg-[var(--accent-soft)] px-2 py-0.5 text-xs leading-none text-[var(--accent-strong)]">
      {children}
    </span>
  );
};
