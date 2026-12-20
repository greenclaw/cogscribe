---
name: db-connection-string-alias-ph-prod
description: "Tools never hold host/port: they use the service name ph_prod from /etc/pgservice.conf, which points at PgBouncer on localhost"
metadata:
  node_type: memory
  type: reference
---

Tools connect with `service=ph_prod`, defined in /etc/pgservice.conf on ph-app01: host localhost, port 6432 (PgBouncer), dbname parcelhub, user ph_app. Report jobs use `service=ph_report` the same way. That keeps hosts and ports out of the code, so moving the database means editing one file. Direct connections to 192.0.2.12 port 5432 are for pg_dump, pg_repack and migrations only, as they need session features that transaction pooling breaks (advisory locks, SET without LOCAL, prepared statements in older drivers).
