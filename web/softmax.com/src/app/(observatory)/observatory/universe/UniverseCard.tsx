import clsx from "clsx";
import { FC, PropsWithChildren, ReactNode } from "react";

export const UniverseCard: FC<
  PropsWithChildren<{
    title?: ReactNode;
    padding?: "sm" | "md";
    className?: string;
    contentClassName?: string;
  }>
> = ({ children, title, padding = "md", className, contentClassName }) => {
  return (
    <div
      className={clsx(
        "bg-surface border-border min-w-0 rounded-lg border shadow-sm",
        className,
      )}
    >
      {title && (
        <div
          className={clsx(
            "border-border flex items-center justify-between border-b py-2",
            padding === "sm" ? "px-3" : "px-5",
          )}
        >
          <div>
            <h2 className="text-foreground my-2 text-2xl font-bold">{title}</h2>
          </div>
        </div>
      )}
      <div
        className={clsx(
          "min-w-0",
          padding === "sm" ? "p-3" : "p-5",
          contentClassName,
        )}
      >
        {children}
      </div>
    </div>
  );
};
