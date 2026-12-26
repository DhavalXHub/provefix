# Design

The website should read like a clear test report: calm, exact and easy to check.

## Three directions

**1. Inspection record.** The paper that comes with a tested part: what was tested, how, what was measured, who repeated it. Cool white paper, ruled lines, tables of results, one ink colour. The page is a sequence of measurements, and nothing on it is louder than a result.

**2. Annotated proof sheet.** A printer's proof with notes in the margin. A serif for reading, the diff in the middle, remarks at the side. Warm and personal, but margins disappear on a phone, and the style draws attention to the writing instead of the results.

**3. Instrument trace.** A run as a recording over time, with each step as a stretch of a long line. Good for showing where time went. Weak for the question that matters, "is this proven?", because the answer is not a matter of time.

A lookup in UI UX Pro Max suggested a fourth: a dark page with green accents, JetBrains Mono and IBM Plex Sans. That is the usual look of developer tools, which the brief rules out, and green would stop meaning "passed".

**Chosen: the inspection record.** It answers the visitor's question first, works as one column on a phone, and suits a stopped run as well as a proven one: a part that fails inspection gets the same form.

## Rules

- **Signature.** Four checks in one line, joined by a rule: the test fails, the change, the same test passes, everything else still passes. The line is solid as far as the proof got. A stopped run uses the same line, and it ends where the run ended.
- **Colour.** Red means failed and green means passed, always with a word and an icon. Ink blue is only for links and actions. Everything else is a cool grey.
- **Type.** Atkinson Hyperlegible Next for text and Atkinson Hyperlegible Mono for code. The Braille Institute drew them so that similar characters are hard to confuse: 0 and O, 1, l and I. That matters on a page where people compare values. Sizes: 14, 16, 18, 22, 28 and 36 px. Numbers have equal width.
- **Structure.** Ruled lines separate things, not boxes. There are no cards inside cards and no shadows.
- **Status.** A proven run says "Proven", a stopped run says "Stopped" and why. No scores.
- **Motion.** None, apart from colour changes on hover and the opening of a section.
- **Size.** Lines of text hold about 75 characters at most. Touch targets are at least 44 px.

## Checks

Screenshots at 375, 768 and 1440 px in light and dark mode, three rounds or more. The results are in [AUDIT.md](AUDIT.md).
