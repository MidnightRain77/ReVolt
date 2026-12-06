# infra/

- `docker-compose.yml` — local stack: PostgreSQL 16, Redis 7, Redpanda (single node, dev mode,
  Kafka API on 9092 in-cluster / 19092 on the host), Redpanda Console under the `tools` profile,
  and the ml-service on port 8001 (http://localhost:8001/docs). Gateway and web are still
  commented placeholders until their images exist.
- `k8s/` — (Stretch) manifests and HPA, added after the Should items.

Every image must support `linux/arm64`; never hard-code `amd64`. Keep total compose memory under
~6 GB (Redpanda is capped at 1 GB, the gateway JVM at `-Xmx512m`).

```bash
make up     # docker compose -f infra/docker-compose.yml --env-file .env up -d --wait
```
