---
name: sftp-partner-dropbox-chroot
description: "Partners deliver files over SFTP to a chrooted account on ph-app01 under /srv/partner-in; files older than 14 days are removed nightly"
metadata:
  node_type: memory
  type: reference
---

Partners that cannot call an API drop files by SFTP on ph-app01. Each has its own chrooted account (internal-sftp) with one public key, home /srv/partner-in/<partner>, write-only into incoming/. A cron at 03:20 deletes files older than 14 days, so tools must pick files up within that time. Adding a partner means a Match block in /etc/ssh/sshd_config.d/partners.conf, a key, and a directory owned by root with mode 755, since sshd refuses a chroot that the user can write. The port is the normal 22, allowed from partner addresses only.
