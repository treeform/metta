# v2 Ink&Print Migration Guide

When PR #11304 (Tournament Architecture v2) merges, apply these changes to bring
v2 pages into the Ink&Print design system.

## 1. Delete `V2_SHELL_STYLE`

In `v2/shared.tsx`, remove the `V2_SHELL_STYLE` object and its `style={}` prop
in `V2Explorer.tsx`. The CSS variables it duplicates are already defined in
`observatory/style.css` and applied via the observatory layout.

## 2. Replace `TAG_COLORS` + `StatusTag`

Replace the v2-local `TAG_COLORS` map and `StatusTag` component with the shared
one:

```tsx
import { StatusTag } from "@observatory/components/StatusTag";
```

Delete the `TAG_COLORS` constant and inline `StatusTag` from `shared.tsx`.

## 3. Replace hardcoded CSS variable references

~150 instances of `text-[var(--fg-muted)]` and similar patterns should use
Tailwind tokens directly:

| v2 pattern                      | Ink&Print class          |
| ------------------------------- | ------------------------ |
| `text-[var(--fg-muted)]`        | `text-foreground-muted`  |
| `text-[var(--fg-subtle)]`       | `text-foreground-subtle` |
| `text-[var(--fg)]`              | `text-foreground`        |
| `bg-[var(--surface)]`           | `bg-surface`             |
| `bg-[var(--surface-alt)]`       | `bg-surface-alt`         |
| `border-[var(--border)]`        | `border-border`          |
| `border-[var(--border-strong)]` | `border-border-strong`   |
| `text-[var(--accent-strong)]`   | `text-accent-strong`     |
| `bg-[var(--accent-soft)]`       | `bg-accent-soft`         |

## 4. v2 semantic color tokens

These tokens are already defined in `style.css` and ready to use:

| Token       | Maps to          | Use case                  |
| ----------- | ---------------- | ------------------------- |
| `streak`    | `ink-sage`       | Winning streaks, positive |
| `breaking`  | `ink-terracotta` | Breaking news, alerts     |
| `exclusive` | Deep terracotta  | Editorial emphasis        |

Use as: `text-streak`, `bg-breaking/10`, `text-exclusive`.

## 5. v1 → v2 concept mapping

| v1 (current) | v2                           |
| ------------ | ---------------------------- |
| Season       | League                       |
| Stage        | Round                        |
| Match        | EpisodeRequest               |
| Pool         | PolicyPool                   |
| _(none)_     | Game, Mod, Variant, Division |
