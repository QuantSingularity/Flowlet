# Responsive UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Make every screen responsive and more polished, per the spec.
**Architecture:** Responsive shared shell + UI kit; targeted fixes in custom screen layouts; new auth/public layout components.
**Tech Stack:** React 19, Tailwind v4, Radix, vitest + Testing Library.
**Spec:** `docs/superpowers/specs/2026-12-22-responsive-ui-design.md`

## Global Constraints

- Single `<nav aria-label="Console">`; tests in `src/tests/console/console.test.tsx` must keep passing.
- No invented figures or compliance claims in public copy.
- `npx tsc --noEmit`, `npm run lint` (0 warnings), `npx vitest run`, `npm run build` all clean.

## Review Focus

- Drawer must close on navigation and on Escape, and not trap scroll when closed.
- Bottom bar must not cover the last row of content (main gets bottom padding on phones).
- DataTable card mode must keep row click and empty/loading/error states.
- Bottom bar items respect permissions like the sidebar.
- Long IDs and amounts must not overflow cards at 375px.

### Task 1: Responsive console shell

Files: `src/console/shell/ConsoleLayout.tsx`, `src/console/shell/nav.ts`; test in `src/tests/console/console.test.tsx`.

- Test: "opens the menu drawer from the top bar and closes it after navigating": click button "Open menu", expect nav `Console` to have `data-open="true"`; click a nav link; expect `data-open="false"`.
- Test: "shows a bottom bar with permitted destinations": `getByRole("navigation", {name: "Quick"})` contains links Overview and Payments.
- Implement: drawer state, backdrop, Escape/route-change close; rail at md–lg; `BOTTOM_NAV` in nav.ts; compact header.

### Task 2: Responsive kit and screens

Files: `src/console/ui.tsx`, `src/console/screens/*.tsx`.

- Test: "renders table rows as cards on phones": mock `useResponsive` → isMobile; DataTable shows header labels next to values in `role="list"`.
- Implement: DataTable card mode, `DetailPane` (inline ≥lg, sheet below), Stat/PageHeader/Card polish; apply `DetailPane` in Ledger, Fraud, Accounts, Workflows, Compliance; fix designer and trace layouts.

### Task 3: Sign-up split screen

Files: `src/components/auth/AuthHero.tsx` (new, shared left panel), `RegisterScreen.tsx`.

- Test: "sign-up shows the three getting-started steps": text "Create your account", "Explore the sandbox", "Go live".

### Task 4: Public header/footer and pages

Files: `src/components/public/PublicHeader.tsx`, `PublicFooter.tsx` (new); `HomePage`, `PaymentsPage`, `CompliancePage`, `DeveloperPortalPage`.

- Test: "public header mobile menu opens": click "Open menu", see link "Developers" in menu.

### Task 5: Verify and ship

Browser check at 375/768/1280 on every screen; full checks; commit; push to `shassani`; no merge.
