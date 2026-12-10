FROM node:24-bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates ripgrep git && rm -rf /var/lib/apt/lists/*
RUN npm install --global --no-audit --no-fund @autorag/librarian@2.17.2 && npm cache clean --force
RUN install -d -o node -g node /state /state/work /state/home /state/config /corpus
ENV HOME=/state/home AUTORAG_HOME=/state/config AUTORAG_CONFIG=/state/config/config.json
USER node
WORKDIR /state/work
CMD ["sleep","infinity"]
