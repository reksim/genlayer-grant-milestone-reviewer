# GrantMilestoneReviewer

An original GenLayer Intelligent Contract that reviews a grant milestone
progress report against the milestone criteria agreed with the grant program.

## How it works

1. The grant program's milestone criteria are passed in as plain text.
2. The grantee's progress report and an evidence summary are passed in as
   plain text.
3. Validators run an LLM under the Equivalence Principle
   (`gl.eq_principle.prompt_comparative`, the `verdict` field must match
   across validators).
4. The contract stores the review on-chain: a verdict of `approve`,
   `revise`, or `reject`, a 0-100 completion score, a one-line reason, and
   a counter of reviews completed.

## Contract

- Source: [`contracts/grant_milestone_reviewer.py`](contracts/grant_milestone_reviewer.py)
- Network: GenLayer Studio (chain 61999)
- Deployed address: `0x7cd9463d5752f8483061AC379928053cb1cD7919`
- Explorer: https://explorer-studio.genlayer.com/address/0x7cd9463d5752f8483061AC379928053cb1cD7919
- Deploy transaction: `0x0a865fd5c2f7ea24009c9257b14968c792d5a26240c468eee0a12ec877330696`
- First `review()` transaction: `0x3786ffad19054f7c97a5167d1da6504821f1aeed5999b3c57649ec5f46d26a80`

## Verified end to end

The first `review()` call (criteria: publish a public repo with working
code, README setup steps, and a documented demo run; report and evidence
matching those criteria) returned, read back on-chain via
`get_last_review()`:

```
approve | score 100 | The repository, README setup/run instructions, and documented demo run all satisfy the milestone criteria with supporting evidence.
```

`get_reviews_done()` returned `1` after that call.

## Methods

- `review(milestone_criteria, progress_report, evidence_summary)` — write;
  runs the LLM review and stores the result.
- `get_last_review()` — view; returns `verdict | score N | reason`.
- `get_reviews_done()` — view; returns the number of reviews completed.
