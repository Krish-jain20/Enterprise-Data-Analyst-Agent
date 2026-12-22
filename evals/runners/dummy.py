"""Not a real system. It proves that the runner and the grading work."""

from evals.runners.cases import Answer, Role


async def always_abstain(question: str, role: Role) -> Answer:
    return Answer(behaviour="abstain", text="Not enough evidence.", cost_usd=0)
