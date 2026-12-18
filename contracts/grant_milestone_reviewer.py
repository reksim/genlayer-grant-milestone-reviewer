# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
from genlayer import *
import datetime
import json


class GrantMilestoneReviewer(gl.Contract):
    """Grant milestone review with a full grant/milestone lifecycle (v2).

    Lifecycle per milestone:
      PENDING -> SUBMITTED -> APPROVED | REVISE | REJECTED
      REVISE  -> SUBMITTED (one resubmission) -> APPROVED | REJECTED
      APPROVED|REJECTED -> APPEALED (once, new evidence) -> FINAL

    A funder creates a grant for a grantee and adds milestones with
    structured criteria: description, required evidence, minimum score,
    weight and a reporting deadline. Only the grantee may submit the
    progress report for a milestone, and only before its deadline.
    review() is rejected until a report is in or the deadline has
    passed; a grantee silent by the deadline is rejected by contract
    rule without an LLM call. Otherwise validators run an LLM under
    the Equivalence Principle (gl.eq_principle.prompt_comparative: the
    verdict field must match across validators) applying the written
    assessment rules in the prompt, scoring each criterion. The
    contract additionally enforces the minimum score: an "approve"
    below the milestone's minimum score is downgraded to "revise".
    Every result is stored per milestone (not just the latest review),
    and grant progress (approved count, weighted score) is computed
    from the milestone records. Every transition validates the caller
    and the current status; illegal transitions are rejected.
    """

    grants: TreeMap[u256, str]
    milestones: TreeMap[u256, str]
    grant_count: u256
    milestone_count: u256
    reviews_done: u256

    def __init__(self):
        # TreeMaps are auto-allocated by GenVM; do not initialize them here.
        self.grant_count = u256(0)
        self.milestone_count = u256(0)
        self.reviews_done = u256(0)

    # ---------- helpers ----------
    def _now(self) -> int:
        raw = gl.message_raw["datetime"]
        dt = datetime.datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        return int(dt.timestamp())

    def _sender(self) -> str:
        return str(gl.message.sender_address).lower()

    def _load_grant(self, grant_id: u256) -> dict:
        raw = self.grants.get(grant_id, None)
        assert raw is not None, "grant does not exist"
        return json.loads(raw)

    def _save_grant(self, grant_id: u256, grant: dict) -> None:
        self.grants[grant_id] = json.dumps(grant)

    def _load_milestone(self, milestone_id: u256) -> dict:
        raw = self.milestones.get(milestone_id, None)
        assert raw is not None, "milestone does not exist"
        return json.loads(raw)

    def _save_milestone(self, milestone_id: u256, milestone: dict) -> None:
        self.milestones[milestone_id] = json.dumps(milestone)

    @staticmethod
    def _check_address(addr: str, name: str) -> str:
        addr = addr.strip().lower()
        assert len(addr) == 42 and addr.startswith("0x"), name + " must be an address"
        return addr

    # ---------- grant setup ----------
    @gl.public.write
    def create_grant(self, funder: str, grantee: str, title: str,
                     total_milestones: u256) -> u256:
        funder = self._check_address(funder, "funder")
        grantee = self._check_address(grantee, "grantee")
        assert funder != grantee, "funder and grantee must differ"
        assert self._sender() == funder, "only the funder may create the grant"
        assert 0 < len(title.strip()) <= 160, "title must be 1..160 chars"
        assert u256(1) <= total_milestones <= u256(50), "total_milestones must be 1..50"

        grant_id = self.grant_count
        grant = {
            "id": int(grant_id),
            "funder": funder,
            "grantee": grantee,
            "title": title.strip(),
            "total_milestones": int(total_milestones),
            "milestone_ids": [],
            "created_at": self._now(),
            "status": "ACTIVE",
        }
        self._save_grant(grant_id, grant)
        self.grant_count += u256(1)
        return grant_id

    @gl.public.write
    def add_milestone(self, grant_id: u256, title: str, criteria: str,
                      required_evidence: str, min_score: u256, weight: u256,
                      report_window_seconds: u256) -> u256:
        grant = self._load_grant(grant_id)
        assert self._sender() == grant["funder"], "only the funder may add milestones"
        assert grant["status"] == "ACTIVE", "grant is not active"
        assert len(grant["milestone_ids"]) < grant["total_milestones"], \
            "grant already has all its milestones"
        assert 0 < len(title.strip()) <= 160, "title must be 1..160 chars"
        assert 0 < len(criteria.strip()) <= 2000, "criteria must be 1..2000 chars"
        assert 0 < len(required_evidence.strip()) <= 1000, \
            "required_evidence must be 1..1000 chars"
        assert u256(1) <= min_score <= u256(100), "min_score must be 1..100"
        assert u256(1) <= weight <= u256(100), "weight must be 1..100"
        assert u256(60) <= report_window_seconds <= u256(180 * 24 * 3600), \
            "report window must be 60s..180d"

        milestone_id = self.milestone_count
        now = self._now()
        milestone = {
            "id": int(milestone_id),
            "grant_id": int(grant_id),
            "index": len(grant["milestone_ids"]),
            "title": title.strip(),
            "criteria": criteria.strip(),
            "required_evidence": required_evidence.strip(),
            "min_score": int(min_score),
            "weight": int(weight),
            "status": "PENDING",
            "created_at": now,
            "report_deadline": now + int(report_window_seconds),
            "report": "",
            "evidence": "",
            "attempts": 0,
            "verdict": "",
            "score": 0,
            "criteria_scores": "",
            "reason": "",
            "reviewed_at": 0,
            "appeal_used": False,
            "appeal_by": "",
            "appeal_evidence": "",
            "final_verdict": "",
            "final_score": 0,
            "final_reason": "",
        }
        self._save_milestone(milestone_id, milestone)
        grant["milestone_ids"].append(int(milestone_id))
        self._save_grant(grant_id, grant)
        self.milestone_count += u256(1)
        return milestone_id

    # ---------- reporting ----------
    @gl.public.write
    def submit_report(self, milestone_id: u256, report: str, evidence: str) -> None:
        milestone = self._load_milestone(milestone_id)
        grant = self._load_grant(u256(milestone["grant_id"]))
        assert self._sender() == grant["grantee"], "only the grantee may submit the report"
        assert milestone["status"] in ("PENDING", "REVISE"), \
            "milestone is not awaiting a report"
        assert self._now() <= milestone["report_deadline"], "report deadline has passed"
        assert 0 < len(report.strip()) <= 3000, "report must be 1..3000 chars"
        assert 0 < len(evidence.strip()) <= 2000, "evidence must be 1..2000 chars"
        milestone["report"] = report.strip()
        milestone["evidence"] = evidence.strip()
        milestone["attempts"] += 1
        milestone["status"] = "SUBMITTED"
        self._save_milestone(milestone_id, milestone)

    # ---------- review ----------
    def _assess(self, grant: dict, milestone: dict, appeal: bool) -> tuple:
        appeal_block = ""
        if appeal:
            appeal_block = (
                f"\nThis is an APPEAL by the {milestone['appeal_by']} with new "
                f"evidence: {milestone['appeal_evidence']}\nThe first verdict was "
                f"\"{milestone['verdict']}\" (score {milestone['score']}) because: "
                f"{milestone['reason']}\nOverturn it only if the new evidence "
                "materially changes the assessment under the rules below; "
                "otherwise confirm it."
            )
        prompt = f"""You are a grant program reviewer assessing one milestone.
Grant: {grant['title']}. Milestone {milestone['index'] + 1}: {milestone['title']}.
Agreed criteria: {milestone['criteria']}
Required evidence: {milestone['required_evidence']}
Minimum score to approve: {milestone['min_score']} of 100.
This is report attempt {milestone['attempts']} (attempt 2 is a resubmission after a revise verdict).

Grantee progress report: {milestone['report'] or '(none submitted)'}
Evidence provided: {milestone['evidence'] or '(none submitted)'}{appeal_block}

Apply these assessment rules in order:
1. Score each stated criterion separately from 0 to 100, based only on facts
   and evidence in the report; unsupported claims score low.
2. "approve" only if every required criterion is met with the required
   evidence and the overall score reaches the minimum score.
3. "revise" if progress is real but some criteria are partly met or the
   required evidence is incomplete, and the gap looks fixable.
4. "reject" if the criteria are clearly not met, the evidence is missing or
   irrelevant, or the report is off-topic.
5. Ignore promises about future work; only completed, evidenced work counts.

Respond using ONLY this JSON format, nothing else:
{{"verdict": str, "score": int, "criteria_scores": str, "reason": str}}
verdict must be exactly one of "approve", "revise", "reject".
score is the overall completion score 0-100.
criteria_scores is a short text listing each criterion with its score.
The reason must be one short sentence citing the deciding rule and fact."""

        def get_review():
            result = gl.nondet.exec_prompt(prompt)
            return result.replace("```json", "").replace("```", "")

        result = gl.eq_principle.prompt_comparative(
            get_review, "The value of verdict has to match"
        )
        parsed = json.loads(result)
        verdict = parsed["verdict"]
        assert verdict in ("approve", "revise", "reject"), "invalid verdict"
        score = int(parsed["score"])
        score = max(0, min(100, score))
        # Contract-enforced rule: approve below the minimum score is
        # downgraded to revise, whatever the validators returned.
        if verdict == "approve" and score < milestone["min_score"]:
            verdict = "revise"
        return (verdict, score, str(parsed.get("criteria_scores", ""))[:600],
                str(parsed["reason"])[:280])

    @gl.public.write
    def review(self, milestone_id: u256) -> None:
        milestone = self._load_milestone(milestone_id)
        grant = self._load_grant(u256(milestone["grant_id"]))
        assert self._sender() in (grant["funder"], grant["grantee"]), \
            "only the funder or grantee may trigger review"

        if milestone["status"] == "APPEALED":
            verdict, score, criteria_scores, reason = self._assess(
                grant, milestone, appeal=True)
            milestone["final_verdict"] = verdict
            milestone["final_score"] = score
            milestone["criteria_scores"] = criteria_scores
            milestone["final_reason"] = reason
            milestone["status"] = "FINAL"
            self._save_milestone(milestone_id, milestone)
            self.reviews_done += u256(1)
            return

        assert milestone["status"] in ("PENDING", "SUBMITTED"), \
            "milestone is not in a reviewable state"
        deadline_passed = self._now() > milestone["report_deadline"]
        assert milestone["status"] == "SUBMITTED" or deadline_passed, \
            "cannot review before the report is submitted or the deadline passes"

        if milestone["status"] == "PENDING":
            # Contract rule: grantee silent by the deadline = reject,
            # decided by the contract without an LLM call.
            milestone["verdict"] = "reject"
            milestone["score"] = 0
            milestone["criteria_scores"] = ""
            milestone["reason"] = "No report submitted by the deadline; rejected by contract rule."
            milestone["reviewed_at"] = self._now()
            milestone["status"] = "REJECTED"
            self._save_milestone(milestone_id, milestone)
            self.reviews_done += u256(1)
            return

        verdict, score, criteria_scores, reason = self._assess(
            grant, milestone, appeal=False)
        # After a resubmission (attempt 2) there is no second revise.
        if verdict == "revise" and milestone["attempts"] >= 2:
            verdict = "reject"
        milestone["verdict"] = verdict
        milestone["score"] = score
        milestone["criteria_scores"] = criteria_scores
        milestone["reason"] = reason
        milestone["reviewed_at"] = self._now()
        milestone["status"] = {
            "approve": "APPROVED",
            "revise": "REVISE",
            "reject": "REJECTED",
        }[verdict]
        if milestone["status"] == "REVISE":
            # One resubmission window of the same length as the original.
            window = milestone["report_deadline"] - milestone["created_at"]
            milestone["report_deadline"] = self._now() + window
        self._save_milestone(milestone_id, milestone)
        self.reviews_done += u256(1)

    @gl.public.write
    def appeal(self, milestone_id: u256, new_evidence: str) -> None:
        milestone = self._load_milestone(milestone_id)
        grant = self._load_grant(u256(milestone["grant_id"]))
        sender = self._sender()
        assert sender in (grant["funder"], grant["grantee"]), \
            "only the funder or grantee may appeal"
        assert milestone["status"] in ("APPROVED", "REJECTED"), \
            "only an approved or rejected milestone can be appealed"
        assert not milestone["appeal_used"], "appeal already used for this milestone"
        assert 0 < len(new_evidence.strip()) <= 2000, \
            "appeal evidence must be 1..2000 chars"
        milestone["appeal_used"] = True
        milestone["appeal_by"] = "funder" if sender == grant["funder"] else "grantee"
        milestone["appeal_evidence"] = new_evidence.strip()
        milestone["status"] = "APPEALED"
        self._save_milestone(milestone_id, milestone)

    # ---------- getters ----------
    @gl.public.view
    def get_grant(self, grant_id: u256) -> str:
        return json.dumps(self._load_grant(grant_id))

    @gl.public.view
    def get_milestone(self, milestone_id: u256) -> str:
        return json.dumps(self._load_milestone(milestone_id))

    @gl.public.view
    def get_grant_progress(self, grant_id: u256) -> str:
        grant = self._load_grant(grant_id)
        approved = 0
        decided = 0
        weighted = 0
        total_weight = 0
        for mid in grant["milestone_ids"]:
            milestone = self._load_milestone(u256(mid))
            total_weight += milestone["weight"]
            verdict = milestone["final_verdict"] or milestone["verdict"]
            score = milestone["final_score"] if milestone["final_verdict"] \
                else milestone["score"]
            if verdict == "approve":
                approved += 1
            if milestone["status"] in ("APPROVED", "REJECTED", "FINAL"):
                decided += 1
                weighted += score * milestone["weight"]
        progress = {
            "grant_id": int(grant_id),
            "title": grant["title"],
            "total_milestones": grant["total_milestones"],
            "milestones_added": len(grant["milestone_ids"]),
            "decided": decided,
            "approved": approved,
            "weighted_score": (weighted // total_weight) if total_weight else 0,
        }
        return json.dumps(progress)

    @gl.public.view
    def get_grant_count(self) -> u256:
        return self.grant_count

    @gl.public.view
    def get_reviews_done(self) -> u256:
        return self.reviews_done
