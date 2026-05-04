# Surface: Cross-cutting — Navigation & Design System

> The shared visual language, layout primitives, and navigation patterns used across every Observatory surface.

## What this surface covers

Everything a user sees that isn't specific to one feature: breadcrumbs, detail page headers, skeleton loaders, medal/rank styling, the broadsheet aesthetic (no cards, cream bg, border-b separators, serif headings), dark mode tokens, and the scrollbar/strikethrough CSS utilities.

## What changed (Leagues UX Restructure)

### Style tokens & CSS utilities (`ux-style-tokens`)
- 5 game color CSS variables (earthy broadsheet tones: terracotta, sage, navy, gold, plum) with dark mode counterparts
- `.ink-strikethrough` — organic brushstroke through text center using `ul.svg` mask
- `.ink-scroll-y` — added `overflow-y: auto` fallback before `overlay` to prevent Tailwind conflicts
- Dark mode medal color softening: terracotta #b36e4e → #c08870, gold #d4a853 → #b89a6a

### Skeleton loaders & shared hooks (`ux-skeletons-hooks`)
- `Skeleton` component — animated pulse placeholder with configurable width/height
- `SkeletonRows` component — 5 shimmer rows for loading states in every detail page
- `useMineIds` hook — extracted from inline useMemo, provides the Set of player/policy IDs belonging to the current user for "You" highlighting
- Removed `card` class from `DataTable` — broadsheet compliance (no white boxes on cream)

### Breadcrumbs & detail headers (`ux-breadcrumbs`)
- Breadcrumbs italicized site-wide, icons removed
- `aria-label="Breadcrumb"` on nav, `aria-current="page"` on terminal crumb
- "Leagues" as root crumb on all hierarchy pages
- Detail header spacing tightened: h1 at `mt-4 mb-0 leading-[1.5]`, subtitle as shadow

### Reference documentation (`ux-docs`)
- `docs/user-reference.md` — Customer-facing surface catalog covering every screen, flow, and interaction
- `docs/apis.md` — 39 API endpoints with response types, params, and caller components

## Contributing PRs

| PR | What it adds |
|----|-------------|
| [#12422](https://github.com/Metta-AI/metta/pull/12422) `maxwell/leagues-index` | Broadsheet card removal, initial design pass |
| [#12425](https://github.com/Metta-AI/metta/pull/12425) `maxwell/you-highlighting` | useMineIds hook |
| [#12426](https://github.com/Metta-AI/metta/pull/12426) `maxwell/leagues-polish` | Game colors, ink-strikethrough, ink-scroll-y, Skeleton/SkeletonRows, dark mode fixes, breadcrumbs, docs |

## API endpoints

None specific to this surface — design system is client-side only.

## Design principles

- **Broadsheet aesthetic**: Content sits directly on the page. No card classes, no white boxes, no bordered panels. Sections separated by border-b rules and whitespace.
- **Empty states always visible**: Skeleton loaders ensure users never see invisible-when-empty elements.
- **Medal colors**: Gold (#1), Silver (#2), Terracotta (#3) — consistent across every standings table.
- **Opacity cap**: Max 0.9 (never full white), fading after rank 10. "You" rows always at max opacity.
