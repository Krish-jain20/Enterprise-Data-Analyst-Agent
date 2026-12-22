# Prompts for Claude Code

Paste one at a time. Use `/clear` between milestones; the files keep the context.

## 1. First message (plan only)
```
Read CLAUDE.md and every file in docs/. Do not write code yet.
Then tell me:
1. In 5 sentences, what we are building
2. Anything unclear, contradictory or risky in the docs
3. Which tools and API keys I need to set up, and free options
4. Your plan for milestone 0
My Python level: [beginner / okay / strong]. My OS: [Windows / Mac / Linux].
Wait for my OK.
```

## 2. Start a milestone
```
Read docs/PROGRESS.md and docs/ROADMAP.md. Plan milestone [N]: files, tests, how we will prove it works, and expected API cost. Wait for my OK.
```

## 3. Build it
```
The plan is approved. Build milestone [N]. Write the checks first. When finished, run them and show me the real output. Then update PROGRESS.md and DECISIONS.md, and commit.
```

## 4. Make sure I understand it
```
Explain milestone [N] to me simply: the data flow, the most important file, and one trade-off. Then ask me 5 interview questions about it, one at a time, and correct my answers.
```

## 5. Independent check
```
Use a subagent with fresh context to review milestone [N] against docs/ROADMAP.md and CLAUDE.md. Look for: numbers without a results file, weak tests, security gaps, and claims the code does not support. Report problems only; do not fix them yet.
```

## 6. Start the website (milestone 8)
```
Read docs/FRONTEND.md. Do not code yet. Propose 2 visual directions for /ask and /proof based on this product, each with type, colour, spacing and one signature detail. I will choose. Then build /ask first, using our real API and real results files.
```

## 7. Full website (milestone 15)
```
Build the remaining pages in docs/FRONTEND.md using the chosen tokens. Every number must load from evals/results/. Check each page with Playwright at 375 and 1440 px, and fix what looks wrong.
```

## 8. Remove the AI look (after a page works)
```
/unslop the /ask page. Keep the design tokens and proof rules in docs/FRONTEND.md. Show me the audit and direction before editing.
```

## 9. When something breaks
```
This fails: [paste the full error]. Expected: [what should happen]. Find the root cause first and explain it. Do not hide the error or weaken the test.
```
