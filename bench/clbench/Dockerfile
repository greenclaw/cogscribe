# Images of the CL-Bench harness, built by `clb.py build`, one target each. No credential is used here.
#   bench       the benchmark's dependencies; its code and data are mounted read-only at run time, never copied in
#   agent       Claude Code with built-in memory; every arm starts from it
#   engram      agent + engram, installed as its plugin
#   claude-mem  agent + claude-mem, installed as its README says
FROM python:3.13-slim@sha256:608ead88b4be5e5f73e861b3fc7cc07076c9565a907051140a252e4d7be36534 AS bench
RUN pip install -q --no-cache-dir uv==0.14.0
WORKDIR /deps
COPY bench/pyproject.toml bench/uv.lock ./
RUN uv sync -q --frozen --no-dev --no-install-project && useradd -m u
USER u
ENV PATH=/deps/.venv/bin:/usr/local/bin:/usr/bin:/bin PYTHONDONTWRITEBYTECODE=1
WORKDIR /clb

FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS agent
ARG CLAUDE_CODE_VERSION
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends git curl ca-certificates procps unzip >/dev/null \
    && rm -rf /var/lib/apt/lists/*
RUN useradd -m u && mkdir -p /workspace && chown u /workspace
USER u
# The paths are the benchmark's own: its prompt names /workspace/.claude/projects/-workspace/memory.
WORKDIR /workspace
ENV PATH=/home/u/.local/bin:/usr/local/bin:/usr/bin:/bin DISABLE_AUTOUPDATER=1 CLAUDE_CONFIG_DIR=/workspace/.claude \
    CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1
RUN curl -fsSL https://claude.ai/install.sh | bash -s "$CLAUDE_CODE_VERSION" >/dev/null && claude --version \
    && mkdir -p .claude/projects/-workspace/memory

FROM agent AS engram
USER root
RUN pip install -q --no-cache-dir uv==0.14.0
COPY engram.tar constraints.txt /tmp/
RUN mkdir -p /opt/engram && tar xf /tmp/engram.tar -C /opt/engram
USER u
RUN mkdir -p /home/u/.cache/huggingface/hub && uv tool install -q -c /tmp/constraints.txt /opt/engram \
    && claude plugin marketplace add /opt/engram && claude plugin install engram@engram && claude plugin list

FROM agent AS claude-mem
ARG CLAUDE_MEM_VERSION
USER root
COPY --from=node:22-trixie-slim@sha256:45721e27b64d8e502e2f73c1662ecc4ec1e21da6c750402cbff7b508b4e42298 /usr/local/ /usr/local/
USER u
ENV CLAUDE_MEM_TELEMETRY=0 CLAUDE_MEM_AUTO_UPDATE=false
# --provider claude is its default and the flag its README names for an install without a sign-in or questions.
RUN npx -y "claude-mem@$CLAUDE_MEM_VERSION" install --ide claude-code --provider claude --no-auto-start \
    && npx -y "claude-mem@$CLAUDE_MEM_VERSION" telemetry disable && claude plugin list && rm -rf /home/u/.npm
# On a normal computer it fetches its search runtime and embedding model at the first search. The closed container cannot, so
# one search with a made-up prompt fetches them here; the store of that search is removed again. The build fails unless a search by
# meaning answered over that one record: without it claude-mem falls back to keywords, and only a line in its answer says so.
RUN claude-mem start && printf '%s' '{"session_id":"00000000-0000-4000-8000-000000000001","cwd":"/workspace","hook_event_name":"UserPromptSubmit","prompt":"warm up"}' \
      | claude-mem hook claude-code session-init \
    && ready=; for i in $(seq 100); do found=$(curl -sf "http://127.0.0.1:$(python3 -c 'import json; print(json.load(open("/home/u/.claude-mem/worker.pid"))["port"])')/api/search?query=warm+up") \
      && printf '%s' "$found" | grep -q '"state":"ready","indexed":[1-9]' && ! printf '%s' "$found" | grep -q 'keyword matching' && ready=1 && break; sleep 3; done \
    ; [ -n "$ready" ] || { echo "no search by meaning: $found" >&2; exit 1; } \
    ; claude-mem stop && find /home/u/.claude-mem -name '*.onnx' -size +1M | grep -q . && cd /home/u/.claude-mem \
    && find . -mindepth 1 -maxdepth 1 ! -name models ! -name runtime ! -name settings.json ! -name .env ! -name telemetry.json \
      ! -name '.settings.json.*' -exec rm -rf {} +
