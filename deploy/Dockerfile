# Product Quality specialist only — AgentCore Runtime A2A (port 9000).
FROM public.ecr.aws/docker/library/python:3.11-slim

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src

RUN pip install --no-cache-dir -e ".[cloud]"

ENV A2A_PORT=9000
EXPOSE 9000

# AgentCore A2A expects 0.0.0.0:9000/ with Agent Card + /ping.
CMD ["python", "-m", "retail_review.a2a.agentcore_entry"]
