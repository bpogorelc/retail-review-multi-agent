# retail-review-multi-agent

Two Strands agents investigate retail complaints. The review agent measures changes in complaint rates and delegates qualifying cases over A2A to a Product Quality agent that checks return records and existing QA cases.

A sales analyst opens the Monday review meeting with a question. “Returns mentions went up for the TrailStep boot. Are customers reporting a product defect, or did the promotion simply bring in more reviews?” The answer determines whether merchandising should ask product quality to investigate.

## Relationship to client work

This repository is a limited public reimplementation of a review-analysis workflow I delivered in production for a client. In that engagement, I worked with sales analysts to define the sentiment, topic and summary questions they needed to answer from customer reviews. The system reduced their review-analysis effort by about 80%. This public edition uses fictional products and synthetic reviews. The weekly defect-investigation scenario and the two-agent A2A design and AWS implementation are specific to this edition. The 80% figure refers to the client engagement.

## Try the investigation

The sample compares two weeks of reviews for the same product. In the first week, 1 of 20 reviews mentions a sole coming loose. In the second, 6 of 20 mention it. Python calculates a rise from 5% to 30%, or 25 percentage points. The agent retrieves representative review excerpts and prepares a brief for merchandising. A human decides whether to investigate the product. Customer reports are evidence of a complaint, and the underlying cause still needs verification.

A second case isolates a promotion effect. Mentions double from 2 to 4 while total reviews double from 20 to 40. The rate stays at 10%. A third case has too few reviews to support a recommendation. These cases make it possible to check both the arithmetic and the decision.

## How merchandising works with Product Quality

The review agent sees feedback and computes period-over-period complaint rates. When a rise meets the sample-size and escalation thresholds, it asks a separate Product Quality agent to investigate via Agent2Agent (A2A). That specialist owns the warehouse returns and QA case tools. Its job is to determine whether someone is already investigating the same SKU and issue, or whether the evidence warrants a new human investigation.

In the planned walkthrough, six current reviews mention sole separation. Product Quality finds two matching synthetic return records and an open case, QA-017. The analyst receives the review IDs, return IDs and existing case reference, and can forward evidence to the owner. Flat-rate and low-volume cases finish without calling the specialist. If the specialist times out, the brief preserves the review findings and marks the quality investigation incomplete.

## Implementation scope

The target stack is Python, Strands Agents SDK, Amazon Bedrock and AgentCore Runtime. Run both agents locally first, then deploy the Product Quality A2A server and invoke it from the local review agent. The public edition uses synthetic fixtures and read-only tools. The client outcome above refers to the original review-analysis engagement. Record actual deployment and test results here after implementation.
