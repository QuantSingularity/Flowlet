# Responsive, more attractive UI: design

**Intent.** Every screen (console, sign-in/up, public pages) should look polished and work on
phones (375px), tablets (768px) and desktops, without changing what the product does.

**Goals**

- Console usable on a phone: menu in a slide-out drawer behind a menu button, a bottom bar with
  the main destinations, compact top bar. Tablet: icon-only rail; the menu button opens the full drawer.
- Tables become cards on phones (header becomes the label), stay tables with horizontal scroll above.
- Stat tiles, charts and side panels reflow by width; side panels open as sheets on small screens.
- Visual polish through the shared kit (cards, headers, stats, nav), so all 14 screens improve together.
- Sign-up gets a split screen like sign-in, with its own left panel (three steps, day-one checklist,
  preview card). Phones show the form only.
- Public pages share one header (with a working mobile menu) and footer, plus a refreshed hero and feature grid.
- Extras: payment trace as a vertical timeline on phones; date range remembered.

**Non-goals.** No backend changes, no new design system, no colour or brand change (purple Flowlet,
console greens and sky blues stay).

**Anti-goals.** Duplicate DOM for responsive variants that would confuse screen readers or tests.

**Marketing copy (owner's decision).** Public-page wording stays as written; only layout changes. The
home page gains a second figures row exactly as supplied: 2M+ transactions/day, 150+ countries supported,
99.99% API uptime, < 1 day setup time. The sandbox examples in page previews are labelled as examples.

**Approaches considered**

1. _Shared kit first (chosen)._ Make the shell and `ui.tsx` primitives responsive (DataTable card mode via
   a width hook, Stat and PageHeader sizing, a `DetailPane` sheet), then touch individual screens only where
   their layout is custom. Most of the effect for the least code, and it stays consistent.
2. _Per-screen rewrites._ More control, but 14 bespoke layouts would drift apart and take far longer.
3. _Separate mobile app shell/routes._ Duplicates screens; rejected.

**Decided.** Tailwind v4 responsive classes; the existing `useResponsive` hook (jsdom defaults to desktop,
so current tests keep working); one `<nav aria-label="Console">` that changes form by width.

**Left to the builder.** Exact spacing values, which four destinations the bottom bar shows (by permission).
