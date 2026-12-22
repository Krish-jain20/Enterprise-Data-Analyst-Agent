# Website

## Goal
In two minutes a recruiter sees what it does, tries it, and checks the proof. An engineer can go deeper and find real traces, failures and trade-offs.

## Pages
| Route | Content |
|---|---|
| `/` | One-sentence explanation, a real recorded answer with its evidence, headline results, links to try it and to GitHub |
| `/ask` | Chat. Live steps (planning, querying, reading, checking). Answer with citations. Evidence panel: SQL, result table, chart, document page with highlight |
| `/proof` | Results: baseline vs current, ablation table, retrieval metrics, judge agreement, dataset version, git SHA, run date |
| `/proof/cases` | Every test case with question, expected, actual, pass or fail. **Failures are shown by default, not hidden** |
| `/reliability` | Latency, cost, error rate, fallback demo, load test |
| `/security` | Attack types, success rate before and after, access-control demo (same question as north and south analyst) |
| `/how-it-works` | Architecture diagram, main decisions, known limitations |

## Proof rules
- Numbers load from `evals/results/*.json` at build time or through the API. Never typed into a component.
- Each number links to the run that produced it.
- Missing data shows "Not measured yet", never a placeholder number.
- Recorded answers are labelled "Recorded run" with the date. Synthetic data is labelled.
- No fake testimonials, user counts, company logos or "trusted by" sections.

## Where each UI source is used
One job each, so the site looks like one product.

| Source | Use it for | Notes |
|---|---|---|
| [Kokonut UI](https://kokonutui.com/) | `/ask`: composer, loading state, tool calls, attachments | Free library is MIT. Pro is paid; do not use Pro components |
| [React Bits](https://www.reactbits.dev/) | `/`: at most ONE text effect or background | MIT + Commons Clause |
| [Motion](https://motion.dev/) | Transitions, list and panel movement | The `motion` package. **Motion UI (motion.dev/ui) is paid**: look for inspiration only, unless the owner has bought it |
| [Anime.js](https://animejs.com/) | `/how-it-works`: draw the architecture lines | Load only on that page |
| [MotionSites](https://www.motionsites.ai/) | Layout ideas for `/` | Free templates only. Adapt; do not paste a whole page |
| [unslop](https://github.com/heydamir/unslop) | Review after a page works | CC BY 4.0: credit Damir Sokolovsky (@heydamir) with a link in the README |

Setup:
```bash
npx shadcn@latest init
claude mcp add --transport http kokonutui https://kokonutui.com/mcp
npx shadcn@latest mcp init --client claude
npm i motion animejs
```
Add to `components.json`:
```json
{ "registries": {
  "@kokonutui": "https://kokonutui.com/r/{name}.json",
  "@react-bits": "https://reactbits.dev/r/{name}.json"
} }
```
Then for example: `npx shadcn@latest add @react-bits/SplitText-TS-TW`. Read each component's code before using it.

## Design direction
A calm, precise analyst's tool. The evidence is the visual: real SQL, real tables, real document pages.

- Before coding, propose 2 directions (type, colour, spacing, one signature detail) and wait for the owner to choose. Save the choice as design tokens.
- One accent colour. Colour carries meaning: supported, unsupported, needs clarification.
- Signature detail to explore: selecting a claim highlights its exact source.
- Specific copy: "Refunds rose in March after the return window changed", not "Unlock powerful insights".

Avoid: purple or blue gradients, glows, glass cards, emoji icons, three identical feature cards, huge vague headlines, everything centred, everything animated.

## Quality bar
- Works at 375 px wide and with the keyboard; visible focus; contrast meets WCAG AA
- Respects `prefers-reduced-motion`
- Real loading, empty, error, "not enough evidence" and "needs clarification" states
- Charts have axis labels, units and a table view
- Lighthouse 90+ for performance and accessibility on `/` and `/proof`
- Check with Playwright screenshots at 375 and 1440 px

## Public demo
Offer about 8 example questions with recorded answers, so the site works even if the backend sleeps or the spending cap is reached. Live questions are rate-limited and say so when the limit is hit.
