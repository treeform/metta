import clsx from "clsx";
import { FC, PropsWithChildren, ReactNode } from "react";

export const Card: FC<
  PropsWithChildren<{
    title?: ReactNode;
    padding?: "sm" | "md";
  }>
> = ({ children, title, padding }) => {
  return (
    <div>
      {title && (
        <h2 className="text-foreground border-border mb-3 border-b pb-2 text-lg font-semibold">
          {title}
        </h2>
      )}
      <div
        className={clsx(
          padding === "sm" && "p-3",
          padding === "md" && "p-5",
          !padding && "p-4",
        )}
      >
        {children}
      </div>
    </div>
  );
};
