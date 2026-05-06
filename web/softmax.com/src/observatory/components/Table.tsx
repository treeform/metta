"use client";
import clsx from "clsx";
import { createContext, FC, PropsWithChildren, use } from "react";

type TableTheme = "large" | "inner" | "light" | "ink";

const TableContext = createContext<{ theme: TableTheme }>({ theme: "large" });

export const Table: FC<PropsWithChildren<{ theme?: TableTheme }>> & {
  Header: FC<PropsWithChildren>;
  Body: FC<PropsWithChildren>;
} = ({ children, theme = "large" }) => {
  return (
    <TableContext value={{ theme }}>
      <div className="overflow-x-auto">
        <table
          className={clsx(
            "w-full border-collapse",
            theme === "large" && "text-sm",
            theme === "inner" && "text-xs",
            theme === "light" && "text-sm",
            theme === "ink" && "text-sm",
          )}
        >
          {children}
        </table>
      </div>
    </TableContext>
  );
};

export const TableHeader: FC<PropsWithChildren> = ({ children }) => {
  const { theme } = use(TableContext);
  return (
    <thead className={theme === "ink" ? "" : "bg-surface-alt"}>
      <tr>{children}</tr>
    </thead>
  );
};

export const TableBody: FC<PropsWithChildren> = ({ children }) => {
  return <tbody>{children}</tbody>;
};

export const TH: FC<
  React.ThHTMLAttributes<HTMLTableCellElement> & {
    sorted?: boolean;
    onSort?: () => void;
  }
> = ({ className, sorted, onSort, children, ...props }) => {
  const { theme } = use(TableContext);

  const isInk = theme === "ink";

  const thClass = clsx(
    isInk
      ? [
          "text-foreground-subtle text-left align-top font-serif text-[11px] font-normal italic tracking-normal",
          // Non-sortable ink headers still get the base underline
          !onSort && "ink-th",
        ]
      : "text-foreground-muted text-left align-top text-xs font-bold tracking-[0.04em] uppercase",
    theme === "large" && "border-border border-b px-3 py-2",
    theme === "inner" &&
      "border-border text-foreground-muted bg-surface-alt border p-1.5",
    theme === "light" && "p-2",
    isInk && "px-2 py-1",
    className,
  );

  return (
    <th className={thClass} {...props}>
      {onSort ? (
        <button
          type="button"
          onClick={onSort}
          className={clsx(
            "cursor-pointer select-none focus-visible:underline focus-visible:outline-none",
            sorted && "ink-th-sorted",
          )}
        >
          {children}
        </button>
      ) : (
        children
      )}
    </th>
  );
};

export const TR: FC<React.HTMLAttributes<HTMLTableRowElement>> = ({
  ...props
}) => {
  return <tr {...props} />;
};

export const TD: FC<
  PropsWithChildren<React.TdHTMLAttributes<HTMLTableCellElement>>
> = ({ children, className, ...props }) => {
  const { theme } = use(TableContext);
  return (
    <td
      className={clsx(
        "align-top",
        theme === "large" && "border-border-subtle border-b px-3 py-2",
        theme === "inner" && "border-border border p-1.5",
        theme === "light" && "p-2",
        theme === "ink" && "border-border-subtle border-b px-2 py-2",
        className,
      )}
      {...props}
    >
      {children}
    </td>
  );
};

Table.Header = TableHeader;
Table.Body = TableBody;
