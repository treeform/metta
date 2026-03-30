import { FC, PropsWithChildren } from "react";

export const UniverseStageStrip: FC<PropsWithChildren> = ({ children }) => {
  return <div className="flex min-w-max items-start gap-1">{children}</div>;
};
