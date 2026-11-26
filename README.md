# retail-review-multi-agent

Two Strands agents investigate retail complaints. The review agent measures changes in complaint rates and delegates qualifying cases over A2A to a Product Quality agent that checks return records and existing QA cases.

A sales analyst opens the Monday review meeting with a question. “Returns mentions went up for the TrailStep boot. Are customers reporting a product defect, or did the promotion simply bring in more reviews?” The answer determines whether merchandising should ask product quality to investigate.

## Relationship to client work

This repository is a limited public reimplementation of a review-analysis workflow I delivered in production for a client. In that engagement, I worked with sales analysts to define the sentiment, topic and summary questions they needed to answer from customer reviews. The system reduced their review-analysis effort by about 80%. This public edition uses fictional products and synthetic reviews. The weekly defect-investigation scenario and the two-agent A2A design and AWS implementation are specific to this edition. The 80% figure refers to the client engagement.

## Try the investigation

The sample compares two weeks of reviews for the same product. In the first week, 1 of 20 reviews mentions a sole coming loose. In the second, 6 of 20 mention it. Python calculates a rise from 5% to 30%, or 25 percentage points. The agent retrieves representative review excerpts and prepares a brief for merchandising. A human decides whether to investigate the product. Customer reports are evidence of a complaint, and the underlying cause still needs verification.

A second case isolates a promotion effect. Mentions double from 2 to 4 while total reviews double from 20 to 40. The rate stays at 10%. A third case has too few reviews to support a recommendation. These cases make it possible to check both the arithmetic and the decision.

**Topics are fixture labels assigned in advance. No classifier was evaluated in this repository.**

### Illustrative policy (documented, Python-enforced)

- Count distinct review IDs per SKU and week.
- Rate = mentions / total reviews; return `null` when total reviews is zero.
- Use unrounded counts and rates for decisions.
- If either period has fewer than 10 reviews → `insufficient_evidence`.
- Else if the rise is at least 15 percentage points → `flag_for_review`.
- Otherwise → `no_material_rise`.
- Cite only current-period review IDs returned for that SKU/topic. Do not infer causal defects or financial losses.

## How merchandising works with Product Quality

The review agent sees feedback and computes period-over-period complaint rates. When a rise meets the sample-size and escalation thresholds, it asks a separate Product Quality agent to investigate via Agent2Agent (A2A). That specialist owns the warehouse returns and QA case tools. Its job is to determine whether someone is already investigating the same SKU and issue, or whether the evidence warrants a new human investigation.

In the planned walkthrough, six current reviews mention sole separation. Product Quality finds two matching synthetic return records and an open case, QA-017. The analyst receives the review IDs, return IDs and existing case reference, and can forward evidence to the owner. Flat-rate and low-volume cases finish without calling the specialist. If the specialist times out, the brief preserves the review findings and marks the quality investigation incomplete.

## Implementation scope

The target stack is Python, Strands Agents SDK, Amazon Bedrock and AgentCore Runtime. Run both agents locally first, then deploy the Product Quality A2A server and invoke it from the local review agent. The public edition uses synthetic fixtures and read-only tools. The client outcome above refers to the original review-analysis engagement.

**Recorded local results (this machine):** offline CLI + A2A handoff verified; `pytest` **13 passed**, 1 cloud test deselected. **No AgentCore deploy was performed here** — cloud steps remain opt-in (see checklist below).

## Setup

Requires Python 3.10+.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -U pip
pip install -e ".[dev]"
```

Optional live Bedrock / AgentCore extras:

```powershell
pip install -e ".[cloud]"
copy .env.example .env
# Set AWS_REGION / BEDROCK_MODEL_ID; never commit secrets.
```

## Exact offline CLI commands (tested)

```powershell
# Rising complaint incidence (1/20 -> 6/20) + real local A2A handoff to QA-017
python -m retail_review investigate --sku TrailStep-BOOT-001 --topic sole_separation --mode offline --specialist-port 9011

# Volume-only / flat rate (2/20 -> 4/40); specialist not called
python -m retail_review investigate --sku PromoTee-TEE-002 --topic shrinkage --mode offline --specialist-port 9012

# Low volume (0/3 -> 2/4); insufficient evidence; specialist not called
python -m retail_review investigate --sku MiniClip-CLIP-003 --topic adhesive_failure --mode offline --specialist-port 9013

# Second rising case with matching returns and no open QA case
python -m retail_review investigate --sku RidgeGrip-SOLE-004 --topic strap_break --mode offline --specialist-port 9014

# Or run the canned set
python -m retail_review scenarios --specialist-port 9000
```

Serve the specialist alone (Agent Card at `/.well-known/agent-card.json`, health at `/ping`, JSON-RPC on `/`):

```powershell
python -m retail_review serve-quality --host 127.0.0.1 --port 9000
```

Then point the review agent at it:

```powershell
python -m retail_review investigate --sku TrailStep-BOOT-001 --topic sole_separation --mode offline --no-managed-specialist --endpoint http://127.0.0.1:9000/
```

### Offline mode label

`--mode offline` uses **deterministic model doubles behind a real HTTP A2A boundary**. The specialist Agent Card description states that offline double. Shared Python tools still compute all numeric fields and decisions.

### Live Strands + Bedrock (requires AWS credentials)

```powershell
$env:AWS_REGION="us-west-2"
$env:BEDROCK_MODEL_ID="us.anthropic.claude-sonnet-4-20250514"
python -m retail_review serve-quality --port 9000
python -m retail_review investigate --sku TrailStep-BOOT-001 --topic sole_separation --mode live --no-managed-specialist --endpoint http://127.0.0.1:9000/
```

## Example brief (actual offline output, TrailStep)

```text
MODE: offline
CORRELATION_ID: corr-demo-readme
STATUS: complete
SKU: TrailStep-BOOT-001
TOPIC: sole_separation (fixture label)
PERIODS: 2024-W40 -> 2024-W41
COUNTS: baseline 1/20, current 6/20
RATES: baseline=0.05, current=0.3
PP_CHANGE: 25.0
DECISION: flag_for_review
EVIDENCE_IDS: REV-TS-W41-01, REV-TS-W41-02, REV-TS-W41-03, REV-TS-W41-04, REV-TS-W41-05, REV-TS-W41-06
EXCERPTS:
- REV-TS-W41-01: Sole separated near the heel after one muddy weekend.
- REV-TS-W41-02: Glue line opened and the outsole flexed away from the upper.
- REV-TS-W41-03: Left boot sole is coming loose at the lateral edge.
- REV-TS-W41-04: Noticed delamination after light rain on day three.
- REV-TS-W41-05: Toe bumper peeled; sole no longer bonded cleanly.
- REV-TS-W41-06: Outsole started lifting while walking on pavement.
QUALITY_REFERRAL:
- endpoint: http://127.0.0.1:9011/
- skill: quality-investigation
- recommendation: route_existing_case
- specialist_status: ok
- cited_return_ids: RET-TS-501, RET-TS-502
- cited_case_ids: QA-017
- owner: qa.owner.demo
- reason: Matching returns found and open case QA-017 already owned by qa.owner.demo.
TOOLS_USED: compare_topic_rate, get_supporting_reviews, a2a.quality_investigation
```

## Tests (actual result)

```powershell
python -m pytest tests -q -m "not cloud"
```

```text
13 passed, 1 deselected in ~3–7s
```

Coverage includes the three scenario decisions, unknown-ID validation, zero denominator, duplicate review IDs, cross-SKU citation rejection, simulated failed tool call, handoff once/zero-call behavior, existing-case routing, new-case recommendation, timeout → incomplete, and cross-SKU specialist rejection.

Cloud smoke (skipped unless `AGENTCORE_RUNTIME_URL` and `BEARER_TOKEN` are set):

```powershell
pytest -m cloud tests/test_cloud_smoke.py -q
```

## Cloud deployment checklist (pending — not run in this session)

Only the Product Quality specialist is in cloud scope. See `deploy/README.md`.

1. Configure AWS credentials locally (do not commit).
2. Set up Cognito/JWT authorizer per [AgentCore A2A docs](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-a2a.html).
3. `pip install -e ".[cloud]"`.
4. Build/deploy specialist (`agentcore build` / `agentcore deploy` or the Dockerfile in `deploy/`).
5. Confirm runtime URL, `/ping`, and authenticated `/.well-known/agent-card.json`.
6. Invoke from the local review agent with `AGENTCORE_RUNTIME_URL` + `BEARER_TOKEN`.
7. Run `pytest -m cloud` and capture correlation IDs / evidence IDs.
8. Clean up the runtime and authorizer resources when finished.

No Bedrock Agents Classic, Agno, UI, or vector database is included.
