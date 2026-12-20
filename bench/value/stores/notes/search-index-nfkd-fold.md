---
name: search-index-nfkd-fold
description: "The knowledge-base search index builder lowercases and strips accents through NFKD so \"Setubal\" finds \"Setúbal\"."
metadata:
  node_type: memory
  type: reference
---

The index builder for the internal knowledge-base search (tools/kbsearch/build.py) lowercases text and decomposes it with NFKD, then drops combining marks, so a query for "Setubal" finds "Setúbal". Ligatures are expanded as a side effect ("ﬁ" becomes "fi"), which is wanted there. The stored page text is not changed, only the index tokens. Do not use this folding for anything shown to people.
