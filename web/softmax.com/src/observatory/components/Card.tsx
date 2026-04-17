import { FC, PropsWithChildren, ReactNode } from "react";

export const Card: FC<
  PropsWithChildren<{
    title?: ReactNode;
    padding?: "sm" | "md";
  }>
> = ({ children, title }) => {
  return (
    <div>
      {title && (
        <h2 className="text-foreground border-border mb-3 border-b pb-2 text-lg font-semibold">
          {title}
        </h2>
      )}
      <div>{children}</div>
    </div>
  );
};
