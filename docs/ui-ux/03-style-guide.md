# 03 · Style guide

[Screen gallery](mockups/index.html) · [Design tokens](design-tokens.json) · [Working CSS](mockups/styles.css) · [Component behaviour](04-ui-spec.md)

## Live app

The React app opens at `/` with an illustrated introduction and the choice to try a demo or register with email. **Sample planner** opens the interactive example on the same page. Choose a day and a task to compare the deadline with its source sentence. The preview runs locally with sample text and needs no mailbox. **Try demo** starts an isolated session when enabled. **Sign in** opens `/login`. A returning student with an active session goes straight to the dashboard or profile setup.

The first visit uses light mode. On public pages, use the settings gear. In the workspace, select the avatar at the bottom of the sidebar to open **Student profile**, **Settings** or **Sign out**. The same menu is available in the collapsed sidebar and mobile drawer. Escape dismisses the profile menu.

Open **Settings → Personalization** to choose Light, Dark or System. System follows the device’s appearance until you choose a manual mode. The browser remembers the preference on this device.

The ADAP AI wordmark is text only. Use warm ivory in light mode and charcoal in dark mode, with clay accents for selections and keyboard focus. Text links such as **View all tasks** use near-black (`#141413`) in light mode and warm white (`#faf9f5`) in dark mode. Keep arrows and underlines as navigation cues. Source Serif 4 sets display headings and quotes. Inter sets controls and body copy. The fonts and [paper flight illustration](../../frontend/src/assets/paper-flight.webp) are served locally. Reduced motion removes the entrance animations.

The [Claude website](https://claude.com/) informed the split introduction and the emphasis on type. The palette draws on [Anthropic’s public color guidance](https://github.com/anthropics/skills/blob/main/skills/brand-guidelines/SKILL.md). ADAP AI uses its own artwork and open fonts.

The dashboard calendar opens on the week of the next dated item, or this week if none remain. It uses up to 100 tasks in deadline order and shows a notice if more exist. Select a day to see its tasks in India time. Clear the date to return to the first five items. **Recent** shows the five newest tasks. **Source** loads the original excerpts on demand. The upcoming deadline skips past, inactive and flagged tasks. Open **View all tasks** to search the complete list and **Filters** to narrow it. The sidebar opens categories directly. Use **Search tasks** or **Ctrl+K** (**Cmd+K** on Mac) to search all saved tasks. Enter submits the query and Escape closes the dialog. On screens narrower than 1060 px the menu button opens the same navigation in a drawer.

Use the [live theme](../../frontend/src/index.css), [landing page styles](../../frontend/src/features/landing/landing.css) and [workspace styles](../../frontend/src/components/workspace.css) for the current implementation. The sections below describe the original offline mockups.

## Original mockup direction

Lead with what the student needs to do, then show when and why. The deep indigo panel draws attention to one confirmed action. Keep the rest of the workspace light so dates, evidence and conflicting information are easy to compare. The line icons, folded-paper logo and notebook illustration are local SVG artwork. No remote assets or fonts are required.

**Demo mode · Synthetic emails** stays visible even on a narrow screen. The preview clock is 11 January 2027 at 9 AM IST. A live session uses the connection labels in the [screen map](01-screens.md#shared-surfaces). Use a word and an icon or shape for status. A badge saying “Eligible” always needs an adjacent reason.

## Light palette and contrast

The following ratios use sRGB relative luminance for the exact foreground and background pairs in the tokens. Check [WCAG text contrast](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html) against unrounded results. Use at least 4.5∶1 for all product text, including captions and placeholders. [Essential graphics and control outlines](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html) need at least 3∶1. The table rounds only for display.

| Use | Foreground | Background | Contrast |
|---|---|---|---:|
| Body text on cards | `foreground` #1c2035 | `card` #ffffff | 16.06∶1 |
| Secondary text on canvas | `muted-foreground` #555e76 | `background` #f5f6fa | 5.99∶1 |
| Primary action | `primary-foreground` #ffffff | `primary` #5143c6 | 7.08∶1 |
| Primary hover | `primary-foreground` #ffffff | `primary-hover` #3e32a6 | 9.49∶1 |
| Selected item | `accent-foreground` #3e32a6 | `accent` #eeecff | 8.17∶1 |
| Eligible | `success` #11654f | `success-soft` #def6ec | 6.17∶1 |
| Needs review | `warning` #854200 | `warning-soft` #fff0d5 | 6.73∶1 |
| Failed or not eligible | `danger` #aa2845 | `danger-soft` #ffe7ee | 5.78∶1 |
| Information | `info` #1d549a | `info-soft` #e5f0ff | 6.54∶1 |
| Destructive action | `destructive-foreground` #ffffff | `destructive` #aa2845 | 6.78∶1 |
| Feature heading | `hero-foreground` #ffffff | `hero` #2b2860 | 13.33∶1 |
| Feature metadata | `hero-muted` #dfddff | `hero` #2b2860 | 10.11∶1 |
| Input edge on canvas | `input` #80889c | `background` #f5f6fa | 3.28∶1 |
| Focus on white | `ring` #5445d3 | `card` #ffffff | 6.63∶1 |

- Use `border` (#dfe3ed) for decorative dividers, `input` for essential field outlines, `muted` (#eff1f6) for quiet surfaces and `card` for content. All field labels use foreground ink.
- In a light badge, pair the semantic ink with its own soft background. In a filled button, use the corresponding white foreground. Reserve danger for failures and destructive actions. A missing profile fact uses warning.
- Show focus with a 3 px ring and a 3 px gap. Use white focus on indigo. For date cells, keep the selected border and add a dashed inner outline on focus. Calendar markers distinguish an opportunity, event and deadline with a diamond, circle and square.
- The static preview shows the light palette. The React app offers Light, Dark and System and remembers the choice in the browser.

## Dark palette

The canvas uses `#10121c` and cards use `#1a1d2b`. Light indigo marks actions and outlined controls use a brighter border than decorative dividers. The same icons and text identify statuses in both themes.

| Use | Foreground | Background | Contrast |
|---|---|---|---:|
| Body text on cards | `foreground` #eff1fb | `card` #1a1d2b | 14.86∶1 |
| Secondary text on canvas | `muted-foreground` #b2bbd1 | `background` #10121c | 9.71∶1 |
| Primary action | `primary-foreground` #211b48 | `primary` #b9afff | 8.09∶1 |
| Needs review | `warning` #ffd88e | `warning-soft` #433422 | 8.82∶1 |
| Issue or failure | `danger` #ffabbc | `danger-soft` #462834 | 7.32∶1 |
| Input edge on card | `input` #737d99 | `card` #1a1d2b | 4.08∶1 |
| Focus on card | `ring` #b9afff | `card` #1a1d2b | 8.48∶1 |

## Type and language

Use **Segoe UI Variable Text**, then Segoe UI, system UI and sans-serif. Set the root at the browser default of 16 px and use rem for text. Let the browser scale it. Use tabular numerals for dates and comparisons.

| Role | Size at default zoom | Weight and line height |
|---|---|---|
| Page heading | 28–34 px, fluid | 700 · 1.22 |
| Feature or gallery heading | 24–32 px or 30–48 px | 700 · 1.22 |
| Section and item headings | 19 and 17 px | 700 · 1.22 |
| Body and editable fields | 15 and 16 px | 400 · 1.5 or 1.4 |
| Button and form label | 14 px | 600 · 1.35–1.5 |
| Captions and status | 13 and 12.5 px | 400 and 650 · 1.35–1.5 |
| Short section labels | 11–11.5 px | 700 · uppercase with 0.105 em tracking |

Use sentence case and verb-led actions. Prefer “Due tomorrow · 12 Jan” over a relative date alone. For date-only notices, write “Time unspecified”. Show the timezone next to exact times. State the missing fact before asking for input. Keep “High confidence” separate from “Eligible”. One describes source evidence and the other describes a rule check.

## Spacing, shape and icons

- Start with a 4 px spacing unit. Use 4–8 px within a label, 12–16 px between related controls, 18–24 px inside cards, and 32 px above desktop content. The page gutter is 16 px on phones. At 900 px show the 224 px sidebar. Below 720 px stack comparison panels.
- Use 7 px corners for labels, 10 px for controls, 12 px for icon tiles and notices, and 16 px for cards and dialogs. Use a circle for the student avatar and today’s date.
- Cards get a subtle 0 / 2 / 4 px shadow in 2% ink. Dialogs use 0 / 18 / 54 px at 16% over a dim backdrop. Preserve visible edges without relying on shadows.
- **ADAP outline** is the inline icon set. Paths use a 24 × 24 view box, a 1.8-unit stroke, rounded ends and current text colour. Use 15–16 px beside metadata, 18–21 px in controls and navigation and 32 px for empty states. Calendar, envelope, signal bars, flag and check circle mean date, source, confidence, priority and a passed rule respectively. Name an icon-only button and hide its decorative SVG from assistive technology.

## Token handoff

The [JSON](design-tokens.json) contains CSS names and string values ready for a light [shadcn/ui theme](https://ui.shadcn.com/docs/theming) and [Tailwind theme variables](https://tailwindcss.com/docs/theme). It is a data file for a future stylesheet. These HTML previews load only `styles.css`.

1. Emit the entries under `shadcn` → `:root` as CSS custom properties. Use complete colour values directly. In particular, `--destructive` and `--danger` have the same ink.
2. Emit `tailwind` → `@theme inline` as Tailwind v4 theme declarations. The colour aliases point at those root properties. For example, `bg-primary text-primary-foreground` styles a button and `bg-warning-soft text-warning` styles an uncertainty label. `rounded-lg shadow-card` gives the panel treatment.
3. Use `spacingPx` as a lookup for the spacing scale and `icons` for SVG sizing. The `stack` and `desktop` breakpoint names start at 45 rem and 56.25 rem. Use the narrow layout as the base.
4. Keep the light values in sync with the standalone preview when revising tokens. Repeat contrast checks for normal, focused, selected, hover and disabled states. See the [keyboard and responsive checks](04-ui-spec.md#accessibility-checks).
