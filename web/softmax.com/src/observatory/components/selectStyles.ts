import { GroupBase, StylesConfig } from "react-select";

export type SelectSize = "sm" | "md" | "lg";

const sizeMap: Record<
  SelectSize,
  { minHeight: string; fontSize: string; padding: string; valuePadding: string }
> = {
  sm: {
    minHeight: "32px",
    fontSize: "0.75rem",
    padding: "6px 10px",
    valuePadding: "0 6px",
  },
  md: {
    minHeight: "36px",
    fontSize: "0.875rem",
    padding: "6px 12px",
    valuePadding: "0 8px",
  },
  lg: {
    minHeight: "40px",
    fontSize: "1rem",
    padding: "8px 12px",
    valuePadding: "0 8px",
  },
};

export function getBaseStyles<O, M extends boolean, G extends GroupBase<O>>(
  size: SelectSize,
): StylesConfig<O, M, G> {
  const s = sizeMap[size];
  const bold = size === "lg";
  return {
    control: (base, state) => ({
      ...base,
      minHeight: s.minHeight,
      fontSize: s.fontSize,
      backgroundColor: "var(--color-surface, #ffffff)",
      borderColor: state.isFocused
        ? "var(--color-accent, #859ebe)"
        : "var(--color-border-strong, #d1d5db)",
      boxShadow: state.isFocused
        ? "0 0 0 2px var(--color-accent-soft, #eef2f7)"
        : "none",
      ":hover": {
        borderColor: state.isFocused
          ? "var(--color-accent, #859ebe)"
          : "var(--color-border-strong, #d1d5db)",
      },
      ...(bold && { fontWeight: 600, minWidth: "200px" }),
    }),
    valueContainer: (base) => ({ ...base, padding: s.valuePadding }),
    singleValue: (base) => ({
      ...base,
      color: "var(--color-foreground, #111827)",
      fontSize: s.fontSize,
      ...(bold && { fontWeight: 600 }),
    }),
    option: (base, state) => ({
      ...base,
      fontSize: s.fontSize,
      padding: s.padding,
      backgroundColor: state.isSelected
        ? "var(--color-accent-soft, #eef2f7)"
        : state.isFocused
          ? "var(--color-surface-alt, #f3f4f6)"
          : "var(--color-surface, #ffffff)",
      color: state.isSelected
        ? "var(--color-accent-strong, #6f86a3)"
        : "var(--color-foreground, #111827)",
      ":active": {
        backgroundColor: "var(--color-accent-soft, #eef2f7)",
      },
    }),
    placeholder: (base) => ({
      ...base,
      color: "var(--color-foreground-muted, #6b7280)",
      fontSize: s.fontSize,
    }),
    menu: (base) => ({
      ...base,
      backgroundColor: "var(--color-surface, #ffffff)",
      border: "1px solid var(--color-border-strong, #d1d5db)",
      zIndex: 50,
    }),
    indicatorSeparator: (base) => ({
      ...base,
      backgroundColor: "var(--color-border-strong, #d1d5db)",
    }),
    dropdownIndicator: (base) => ({
      ...base,
      color: "var(--color-foreground-muted, #6b7280)",
      ":hover": {
        color: "var(--color-accent-strong, #6f86a3)",
      },
    }),
    multiValue: (base) => ({
      ...base,
      backgroundColor: "var(--color-accent-soft, #eef2f7)",
      border: "1px solid var(--color-accent, #859ebe)",
    }),
    multiValueLabel: (base) => ({
      ...base,
      color: "var(--color-accent-strong, #6f86a3)",
      fontSize: s.fontSize,
      padding: "1px 4px",
    }),
    multiValueRemove: (base) => ({
      ...base,
      color: "var(--color-accent-strong, #6f86a3)",
      ":hover": {
        backgroundColor: "var(--color-accent, #859ebe)",
        color: "#fff",
      },
    }),
  };
}

export function mergeStyles<O, M extends boolean, G extends GroupBase<O>>(
  base: StylesConfig<O, M, G>,
  overrides?: StylesConfig<O, M, G>,
): StylesConfig<O, M, G> {
  if (!overrides) return base;
  const merged = { ...base } as Record<string, unknown>;
  for (const key of Object.keys(overrides)) {
    const baseFn = (base as Record<string, unknown>)[key];
    const overFn = (overrides as Record<string, unknown>)[key];
    if (typeof baseFn === "function" && typeof overFn === "function") {
      merged[key] = (provided: unknown, state: unknown) =>
        (overFn as (p: unknown, s: unknown) => unknown)(
          (baseFn as (p: unknown, s: unknown) => unknown)(provided, state),
          state,
        );
    } else {
      merged[key] = overFn;
    }
  }
  return merged as StylesConfig<O, M, G>;
}
