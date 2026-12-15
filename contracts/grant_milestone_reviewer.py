# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
from genlayer import *
import json


class GrantMilestoneReviewer(gl.Contract):
    """Reviews a grant milestone progress report against agreed criteria.

    A grant program states its milestone criteria in plain text. The
    grantee submits a progress report plus an evidence summary, also in
    text. Validators run an LLM under the Equivalence Principle
    (prompt_comparative: the verdict field must match across validators)
    and the contract stores the review on-chain: approve, revise, or
    reject, with a 0-100 completion score and a one-line reason.
    """

    last_verdict: str
    last_score: u256
    last_reason: str
    reviews_done: u256

    def __init__(self):
        self.last_verdict = "none"
        self.last_score = u256(0)
        self.last_reason = ""
        self.reviews_done = u256(0)

    @gl.public.write
    def review(self, milestone_criteria: str, progress_report: str, evidence_summary: str) -> None:
        prompt = f"""You are a grant program reviewer checking one milestone.

Agreed milestone criteria: {milestone_criteria}
Grantee progress report: {progress_report}
Evidence summary provided: {evidence_summary}

Judge only whether the report and evidence show the criteria are met.
Choose exactly one verdict:
- "approve" if the criteria are clearly met
- "revise" if progress is real but incomplete or evidence is thin
- "reject" if the criteria are clearly not met or the report is off-topic

Also give a completion score from 0 to 100.

Respond using ONLY this JSON format, nothing else:
{{"verdict": str, "score": int, "reason": str}}
The reason must be one short sentence."""

        def get_review():
            result = gl.nondet.exec_prompt(prompt)
            result = result.replace("```json", "").replace("```", "")
            return result

        result = gl.eq_principle.prompt_comparative(
            get_review, "The value of verdict has to match"
        )
        parsed = json.loads(result)
        verdict = parsed["verdict"]
        assert verdict in ("approve", "revise", "reject")
        score = int(parsed["score"])
        if score < 0:
            score = 0
        if score > 100:
            score = 100
        self.last_verdict = verdict
        self.last_score = u256(score)
        self.last_reason = str(parsed["reason"])[:280]
        self.reviews_done += u256(1)

    @gl.public.view
    def get_last_review(self) -> str:
        return self.last_verdict + " | score " + str(self.last_score) + " | " + self.last_reason

    @gl.public.view
    def get_reviews_done(self) -> u256:
        return self.reviews_done
