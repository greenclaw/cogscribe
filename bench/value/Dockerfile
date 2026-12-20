# Agent and checker image. Built by `run.py build` from a context holding engram.tar (git archive of the
# commit under test), constraints.txt (its locked dependencies) and entry.py. No credential is used here.
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
ARG CLAUDE_CODE_VERSION
ARG CACHETOOLS_COMMIT=e1d6511a04d61a819c61691965b5bbdc7511418c
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends git curl ca-certificates procps >/dev/null \
    && rm -rf /var/lib/apt/lists/*
RUN pip install -q --no-cache-dir uv==0.14.0 pytest==9.2.0
# The base of our own tasks: cachetools (MIT) without history, CI files and agent instructions.
RUN git clone -q https://github.com/tkem/cachetools /opt/cachetools && cd /opt/cachetools \
    && git checkout -q $CACHETOOLS_COMMIT && rm -rf .git .github AGENTS.md
RUN useradd -m u && mkdir -p /out && chown u /out
USER u
WORKDIR /home/u
ENV PATH=/home/u/.local/bin:/usr/local/bin:/usr/bin:/bin DISABLE_AUTOUPDATER=1
RUN curl -fsSL https://claude.ai/install.sh | bash -s "$CLAUDE_CODE_VERSION" >/dev/null && claude --version
COPY engram.tar constraints.txt /tmp/
RUN mkdir -p /tmp/engram .cache/huggingface/hub && tar xf /tmp/engram.tar -C /tmp/engram \
    && uv tool install -q -c /tmp/constraints.txt /tmp/engram && engram --help >/dev/null
COPY entry.py /entry.py
