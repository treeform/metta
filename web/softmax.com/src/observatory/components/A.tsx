import clsx from "clsx";
import { ComponentProps, FC } from "react";

export const A: FC<ComponentProps<"a">> = ({
  className,
  children,
  ...props
}) => {
  return (
    <a
      {...props}
      className={clsx(
        className,
        "text-[var(--accent-strong)] no-underline hover:text-[var(--accent)] hover:underline",
      )}
    >
      {children}
    </a>
  );
};
