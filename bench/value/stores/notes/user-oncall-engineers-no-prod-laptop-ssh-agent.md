---
name: user-oncall-engineers-no-prod-laptop-ssh-agent
description: "The team's second infra engineer wants agent forwarding off everywhere; use ProxyJump, and say so when a command needs forwarding"
metadata:
  node_type: memory
  type: user
---

The second infra engineer insists that ssh agent forwarding is never used, a rule since the key-hygiene review in 2026-07. All hops use ProxyJump with the client's own key. If a documented step seems to need forwarding (for example git pull on a host), the answer is a read-only deploy key on that host, not -A. When writing ssh commands for this team, use `-J` and never `-A`. The same person reviews changes to /etc/ssh/sshd_config and expects PasswordAuthentication no to stay.
