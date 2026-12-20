---
name: db-roles-and-grants-map
description: "Four Postgres roles: ph_app (read/write), ph_report (read only), ph_dump (read, for backups), ph_admin (owner, humans only via sudo)"
metadata:
  node_type: memory
  type: reference
---

Postgres roles on ph-db01: ph_app has read/write on application tables and is used by cron tools and the API. ph_report is read only, for report jobs and analysts. ph_dump is read only with access to everything including sequences, used by the nightly dump. ph_admin owns the schema and is used only for migrations. New tables need explicit GRANTs to ph_report and ph_dump; the 2026-06 drill failed first on a table created without the dump grant. Default privileges are set for ph_admin since 2026-06-18, but verify.
