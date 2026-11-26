# Opt-in cloud deployment (Product Quality specialist only)

Local offline and local A2A demos do **not** require AWS. Deploy the specialist only after the local walkthrough works.

Follow the current AWS docs for A2A on AgentCore Runtime:

- [Deploy A2A servers in AgentCore Runtime](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-a2a.html)
- Protocol: JSON-RPC A2A, Agent Card at `/.well-known/agent-card.json`, health at `/ping`, container port **9000**, transport JSONRPC
- Compatible stack used by this repo: `a2a-sdk~=0.3.26`, `strands-agents`, `bedrock-agentcore[a2a,strands-agents]`

## Prerequisites (not performed by this repo)

1. AWS credentials configured in your environment (never commit them).
2. Cognito (or other JWT authorizer) set up per the AgentCore A2A guide; export `REGION`, `POOL_ID`, `CLIENT_ID`.
3. AgentCore CLI installed (`agentcore`).

## Suggested commands (verify against current AWS docs)

```bash
pip install -e ".[cloud]"
# Scaffold / register an A2A runtime with your authorizer (see AWS guide).
# Build and deploy the specialist image / runtime:
agentcore build
agentcore deploy
agentcore status --json
```

Export runtime values after a successful deploy (example shapes only):

```bash
export AGENT_ARN="arn:aws:bedrock-agentcore:REGION:ACCOUNT:runtime/..."
export BEARER_TOKEN="..."   # from your Cognito / token helper
export AGENTCORE_RUNTIME_URL="https://bedrock-agentcore.REGION.amazonaws.com/runtimes/<urlencoded-arn>/invocations/"
```

Authenticated discovery and invocation from the local review agent:

```bash
# Discover Agent Card (authenticated)
python -c "import asyncio,os; from retail_review.a2a.client import discover_agent_card; print(asyncio.run(discover_agent_card(endpoint=os.environ['AGENTCORE_RUNTIME_URL'], timeout_seconds=60, headers={'Authorization': f\"Bearer {os.environ['BEARER_TOKEN']}\", 'X-Amzn-Bedrock-AgentCore-Runtime-Session-Id': 'corr-smoke'})))"

# Local review agent -> remote specialist
set A2A_ENDPOINT=%AGENTCORE_RUNTIME_URL%
retail-review investigate --sku TrailStep-BOOT-001 --topic sole_separation --mode offline --no-managed-specialist --endpoint %AGENTCORE_RUNTIME_URL%
```

Cloud smoke test (skipped unless env vars are set):

```bash
pytest -m cloud tests/test_cloud_smoke.py -q
```

## Cleanup

Use the AgentCore CLI / console to delete the runtime and related authorizer resources you created. This repository does not record a successful deploy or cleanup result until you run those steps.
