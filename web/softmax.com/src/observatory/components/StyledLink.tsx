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
        ? "text-accent-strong hover:text-accent no-underline hover:underline"
        : "text-foreground hover:text-accent no-underline transition-colors",
    )}
  />
);
