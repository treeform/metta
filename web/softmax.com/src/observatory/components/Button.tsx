import clsx from "clsx";
import { FC } from "react";

export function getButtonClassName(
  size: "sm" | "md" | "lg",
  theme: "primary" | "secondary" | "tertiary",
  disabled: boolean = false,
  wide: boolean = false,
) {
  return clsx(
    "rounded-md",
    wide && "w-full",
    size === "sm" && "px-2 py-0.5 text-xs border",
    size === "md" && "px-4 py-1 text-sm border-2",
    size === "lg" && "px-6 py-2 text-base border-2",
    theme === "primary" && [
      "border-[var(--accent)] bg-[var(--accent)] text-white",
      !disabled &&
        "hover:border-[var(--accent-strong)] hover:bg-[var(--accent-strong)]",
    ],
    theme === "secondary" && [
      "border-[var(--accent)] text-[var(--accent-strong)] bg-surface",
      !disabled && "hover:bg-[var(--accent-soft)]",
    ],
    theme === "tertiary" && [
      "border-border-strong text-foreground-muted bg-transparent",
      !disabled && "hover:bg-surface-alt hover:text-foreground",
    ],
    disabled ? "opacity-50 cursor-not-allowed" : "cursor-pointer",
  );
}

export const Button: FC<{
  onClick?: () => void;
  children: React.ReactNode;
  theme?: "primary" | "secondary" | "tertiary";
  type?: "button" | "submit";
  size?: "sm" | "md" | "lg";
  disabled?: boolean;
  wide?: boolean;
}> = ({
  onClick,
  children,
  theme = "secondary",
  type = "button",
  size = "md",
  disabled = false,
  wide = false,
}) => {
  return (
    <button
      className={getButtonClassName(size, theme, disabled, wide)}
      onClick={onClick}
      type={type}
      disabled={disabled}
    >
      {children}
    </button>
  );
};
