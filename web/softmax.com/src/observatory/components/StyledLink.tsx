import clsx from "clsx";
import Link, { LinkProps } from "next/link";
import { ComponentProps, FC } from "react";

export const StyledLink: FC<
  LinkProps & ComponentProps<"a"> & { theme?: "normal" | "muted" }
> = ({ className, theme = "normal", ...props }) => (
  <Link
    {...props}
    className={clsx(
      className,
      theme === "normal"
        ? "text-[var(--accent-strong)] no-underline hover:text-[var(--accent)] hover:underline"
        : "text-foreground no-underline transition-colors hover:text-[var(--accent)]",
    )}
  />
);
