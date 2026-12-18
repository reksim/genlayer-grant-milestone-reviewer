# GrantMilestoneReviewer v2

An original GenLayer Intelligent Contract that manages a grant's
milestones through a full lifecycle and reviews each milestone report
against structured criteria, with the assessment rules enforced by the
contract — not just described in a prompt.

v2 answers the steward feedback on v1 (which only parsed an LLM verdict
and stored the latest review): it adds a grant/milestone lifecycle,
per-milestone records, written assessment rules, and contract-enforced
thresholds.

## Lifecycle

```
PENDING -> SUBMITTED -> APPROVED | REVISE | REJECTED
REVISE  -> SUBMITTED (one resubmission) -> APPROVED | REJECTED
APPROVED|REJECTED -> APPEALED (once, new evidence) -> FINAL
```

1. `create_grant(funder, grantee, title, total_milestones)` — only the
   funder may create the grant.
2. `add_milestone(grant_id, title, criteria, required_evidence,
   min_score, weight, report_window_seconds)` — only the funder;
   criteria are structured (description, required evidence, minimum
   score, weight, reporting deadline).
3. `submit_report(milestone_id, report, evidence)` — only the grantee,
   only before the deadline, only while `PENDING` or `REVISE`.
4. `review(milestone_id)` — rejected until a report is in or the
   deadline has passed. A grantee silent by the deadline is rejected
   by contract rule without an LLM call. Otherwise validators run an
   LLM under the Equivalence Principle
   (`gl.eq_principle.prompt_comparative`, the `verdict` field must
   match across validators) applying the written assessment rules:
   per-criterion scoring, approve only if every required criterion is
   met with the required evidence at or above the minimum score,
   revise for real-but-incomplete progress, reject for missing or
   irrelevant evidence, and only completed evidenced work counts.
   The contract additionally enforces the minimum score (an approve
   below it is downgraded to revise) and allows no second revise
   after a resubmission.
5. `appeal(milestone_id, new_evidence)` — once per milestone, by the
   funder or grantee; the appeal ruling (`FINAL`) overturns only if
   the new evidence materially changes the assessment.

Every result — verdict, score, per-criterion scores, reason — is
stored per milestone. `get_grant_progress(grant_id)` computes decided
and approved counts plus the weighted score from the milestone
records. Every transition validates the caller and the current
status; illegal transitions are rejected.

## Contract

- Source: [`contracts/grant_milestone_reviewer.py`](contracts/grant_milestone_reviewer.py)
- Network: GenLayer Studio (chain 61999)
- Deployed address (v2): `0x5eAc3dA677166507aDFd739CFf52A652a69a776d`
- Explorer: https://explorer-studio.genlayer.com/address/0x5eAc3dA677166507aDFd739CFf52A652a69a776d
- Deploy transaction: `0xd06eecc62cbbf8de26a371b03ecb2220eb6b4cc81690a6bd33c8855357c16390`

## Verified end to end (grant 0, two milestones)

- `create_grant` tx `0x585ef32bedb1b25aab0055588941e1fd1aeb175d951fad1dc2253c0ecbe757ce`
- Milestone 0 "Working prototype" (weight 60, min score 70): report
  submitted by the grantee, `review` tx
  `0x288564d01d74bc2a8dd42f056f579dd52609e495f883a99ef896882ed1fb0429`
  returned **approve, score 100** (criteria A/B/C all 100), status
  `APPROVED`, read back via `get_milestone(0)`.
- Milestone 1 "User documentation and tests" (weight 40, min score
  70): first report was incomplete (guide draft only, no tests, no
  changelog); `review` tx
  `0xdbae22810e784183176599157f35782ac9de39909726380926ddbe30e013dd8c`
  returned **revise, score 17** (A 50, B 0, C 0), status `REVISE`
  with a fresh resubmission deadline. The grantee resubmitted with
  the completed guide, 26 passing tests and a changelog entry;
  `review` tx
  `0x19bd870244efa37dc87b5f557334083dccbf596965cae0245ee72f8d7de9f294`
  returned **approve, score 87**, status `APPROVED`.
- `get_grant_progress(0)` returned: total 2, decided 2, approved 2,
  weighted score 94. `get_reviews_done()` returned 3.

## Methods

- `create_grant(funder, grantee, title, total_milestones)` — write.
- `add_milestone(grant_id, title, criteria, required_evidence,
  min_score, weight, report_window_seconds)` — write, funder only.
- `submit_report(milestone_id, report, evidence)` — write, grantee only.
- `review(milestone_id)` — write, funder or grantee.
- `appeal(milestone_id, new_evidence)` — write, once per milestone.
- `get_grant(grant_id)`, `get_milestone(milestone_id)`,
  `get_grant_progress(grant_id)` — views returning JSON records.
- `get_grant_count()`, `get_reviews_done()` — views.
