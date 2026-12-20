---
name: dev-postgres-port-5433
description: "docker-compose.dev.yml maps postgres to host port 5433, since many laptops already run a local postgres on 5432."
metadata:
  node_type: memory
  type: reference
---

docker-compose.dev.yml publishes the dev postgres on 127.0.0.1:5433 and the .env.example value DATABASE_URL points at it. 5432 was the original choice and collided with Homebrew postgres on three laptops in the first week. Credentials in the compose file are placeholders (user ph_dev, password 'dev-only'), and the container is not exposed beyond loopback. Data lives in a named volume, phdev_pgdata; make dev-reset removes it and reseeds. Only the reports and partner tools need postgres; everything else runs on sqlite.
