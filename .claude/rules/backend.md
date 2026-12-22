---
paths:
  - "backend/**/*.py"
---
# Backend rules
- Type hints everywhere. Pydantic models at every agent boundary.
- All LLM calls go through `backend/app/gateway/`. Never call a provider SDK elsewhere.
- Prompts live in versioned files, not inline strings.
- Take the user's role and region from the session, never from the prompt or model output.
- Use async for I/O. Set a timeout on every external call.
- Tests use a fake LLM. No test needs a real API key.
