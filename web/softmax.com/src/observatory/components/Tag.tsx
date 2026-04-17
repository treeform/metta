import { FC, PropsWithChildren } from "react";

export const Tag: FC<PropsWithChildren> = ({ children }) => {
  return (
    <span className="border-accent bg-accent-soft text-accent-strong rounded border px-2 py-0.5 text-xs leading-none">
      {children}
    </span>
  );
};
