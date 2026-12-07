# ReVolt MCP server (CLAUDE.md §15 Agent tools)
#
# One image, two transports: stdio (Claude Desktop / Claude Code launch it) and streamable HTTP
# on 8090 (`--profile agents` in infra/docker-compose.yml). It only talks to the gateway, so it
# holds no database credentials and no model keys.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    REVOLT_MCP_TRANSPORT=streamable-http \
    REVOLT_MCP_HOST=0.0.0.0 \
    REVOLT_MCP_PORT=8090

WORKDIR /app

COPY pyproject.toml ./
COPY revolt_mcp ./revolt_mcp
RUN pip install --no-cache-dir .

RUN useradd --create-home --uid 10001 revolt
USER 10001

EXPOSE 8090

CMD ["python", "-m", "revolt_mcp"]
