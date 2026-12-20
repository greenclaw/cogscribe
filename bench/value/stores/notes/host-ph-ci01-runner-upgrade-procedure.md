---
name: host-ph-ci01-runner-upgrade-procedure
description: "Upgrading the CI runner: drain by pausing it in settings, wait for idle, apt upgrade, resume; takes 10 minutes"
metadata:
  node_type: memory
  type: reference
---

To upgrade the CI runner on ph-ci01: pause the runner in the CI settings so no new jobs start, wait until `gitlab-runner status` style output shows no active jobs (the sim label may take up to 8 minutes), run the package upgrade, restart the service, resume, and trigger the 'hello' job in the ops repo to confirm all three labels pick work. Skipping the pause once cancelled a build mid-push and left a half-written image tag in the registry. Do it Tuesday to Thursday, in office hours.
