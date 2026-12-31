---
name: harness-ui
description: "Use when the user wants a page designed, redesigned or made to look better or less like an AI template (صمّم صفحة, حسّن شكل الصفحة, شكلها معمول بالـ AI, landing page, redesign, make it look good): lists what breaks ten fixed design rules, fixes them in order, and shows desktop and phone screenshots before it is called done. Not for a page that does not display or work correctly (harness-bug), new behavior or data (harness-workflow), or one color or text the user already named (a small edit)."
---

# harness-ui

Ten rules keep a page from looking generated. They apply to every page of the project, new or old, in any framework. The user can waive a rule in their own words; name the waiver in the result.

## 1. Look before asking
Read the page, its styles, the design tokens or theme, and the shared components. Find how the project starts. Reuse what is there: the existing font, accent color, spacing tokens and components win over new ones when they satisfy the rules. A shared component changes other pages too: say which.

An existing purple or indigo accent is often a template default, not a brand color. If nothing in the project shows that it is the brand, keep it for now, say so, and suggest one other color that suits the subject.

## 2. Ask once for what only the user knows
Search the project first (README, content files, other pages, image folders). Then ask, in one message, only for what is still missing:
- **What and for whom**, for the headline (rule 5).
- **Photos:** a folder or a link (rule 6).
- **Facts:** the prices, dates and numbers the page may show, and where each one comes from (rule 7).

Never fill a gap with an invention or a placeholder that looks real. If the user has no answer yet, leave that part out of the page and list it as open. When two sources disagree, such as a price, use the one with a named source or a later date and tell the user both values. Everything else, such as which font, is your decision: choose, and say why in one line.

## 3. The rules

| # | Rule | What breaks it |
|---|---|---|
| 1 | No purple glow, no gradient text. Flat colors. | gradients on surfaces, buttons or text, `background-clip: text`, colored or blurred glow shadows, blurred blobs |
| 2 | No italic accent word in headlines. | `<em>`, `<i>` or an `italic` class in a heading; one word in another font or color |
| 3 | No tiny all-caps label above a heading. Delete it, do not restyle it. | "eyebrow" or "kicker" text, `uppercase` with `letter-spacing` before a heading, and the same small label in a script without capitals, such as Arabic |
| 4 | No status dots, pills or sparkle badges. | "Now available" pills, pulsing dots, ✨ and sparkle icons. A real state, such as an order's, is written as a plain word |
| 5 | The headline says what the user does and for whom. | slogans that fit any company: "Build the future", "Reimagined", "Seamless" |
| 6 | Real photos from the user. No empty beige page. | stock or generated pictures shown as real, gray boxes, abstract blobs, a cream page with text only |
| 7 | Real data only. Remove numbers nobody can check. | "10k+ happy customers", "99.9%", invented testimonials, names, logos, ratings, prices or dates |
| 8 | One font and one accent color. | a second family (a serif for headings, a mono for labels), a second accent. Neutrals are not accents; red for an error is allowed only for an error. For Arabic and English together choose one family that has both |
| 9 | One spacing scale on every page. | values outside the scale, a different section padding on each page. Define the steps once, in tokens or the theme |
| 10 | Animate one moment, not every section. | fade-in on scroll in each section, hover lift on every card. Keep or choose the one that helps the visitor most, say which it is, and turn it off under `prefers-reduced-motion` |

Removing decoration is not the design. What is left has to carry the page: clear order of importance, type sizes with real contrast between them, photos used large, and a layout that follows the content instead of three equal cards by habit.

## 4. List first, then fix
1. **List.** Before any edit, show what breaks each rule, from 1 to 10: the rule, `file:line`, what is there, and what it becomes. Write "nothing" for a rule that is kept. Check the rendered page as well as the code, because a component library can bring in a gradient or an animation. For a new page there is nothing to list: say how each rule will be met.
2. **Fix, in the order of the rules.** Rules that touch the same lines may be done in one edit; report them in order. Listing does not need an approval; go on, unless an answer from step 2 is missing for that rule. Then fix the others and leave that one open.
3. **Change appearance only.** Keep behavior, links, form fields, analytics hooks, labels for screen readers and tests. If a fix needs new behavior, stop and say so. If you see something that does not work, such as a form that sends nothing, report it and leave it. Delete a piece of content only when a rule requires it, and name it in the result.
4. **Keep it usable.** Text contrast of at least 4.5:1, visible keyboard focus, `alt` text on photos, tap targets of at least 44px, `dir="rtl"` layout correct for Arabic, no sideways scroll on a phone.

## 5. Show, then finish
Take screenshots of the full page, for each page you changed, from the running project, at 1440px and at 390px wide, after the last edit. Use the browser tool you have, a runner that the project has, or a browser already installed on this machine in headless mode. Ask before installing anything. If the tool can save files, use `.claude/harness/.state/ui/`, which git ignores. Check that the phone picture is really 390px wide: some browsers do not open a narrower window than about 500px and cut the page instead. Stop the server you started.

Look at both pictures yourself, go through the ten rules again against what you see, fix what fails and take them again. Then run `python .claude/harness/tools/check.py`; if it says "No checks", tell the user that nothing was tested automatically.

Show the user both screenshots of the page they asked for (or give the file paths when the chat cannot show pictures) with: what changed by rule, content that was removed, waived rules, and what is still open. **Without both screenshots the page is not done:** say that it was not seen, why, and what the user can run to see it. Never describe a screenshot you did not take.
