---
name: incident-2026-07-19-cron-env-path
description: "A cron job failed for nine days in July 2026 because cron's PATH lacked /opt/parcelhub/venv/bin; now set at top of crontab"
metadata:
  node_type: memory
  type: project
---

On 2026-07-19 the weekly carrier-rates refresh began failing, and nobody saw it until 2026-07-28 when a rate lookup returned stale numbers. Cron's default PATH did not include /opt/parcelhub/venv/bin, so the entry found the system python without the dependencies.
**Why:** output went to cron.log, which nobody reads, and there was no freshness alert on that job.
**How to apply:** the crontab now starts with an explicit PATH line. New jobs also get a success marker file and a row on the 'Cron freshness' dashboard.
