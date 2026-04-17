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
        "text-accent-strong hover:text-accent no-underline hover:underline",
      )}
    >
      {children}
    </a>
  );
};
