---
name: web-recon
description: Map target technologies, routes, and observable interfaces into typed case observations. Use when a supervisor assigns capabilities: web.recon.surface.
license: project
compatibility: OpenTgtyLab Worker Protocol v1; manifest web.recon@1.0.0.
metadata:
  open-tgtylab-id: web.recon
  version: 1.0.0
  digest: a4bd3c735d44a32c949ae60557c4165f9fbd5395669588c5aa6cbe7add0c190e
allowed-tools: http.observe
---

# Web Recon Procedure

1. Load the assigned scope and known observations. Finish when every request candidate is shown to be inside the scope snapshot.
2. Capture one bounded baseline per entry point, then map routes and client-visible API references from those artifacts. Finish when each observation links to a source artifact.
3. Normalize technologies, endpoints, methods, parameters, redirects, and blockers. Finish when duplicates collapse to stable entity keys.
4. Return a typed WorkerResult with graph relations and the smallest useful next capabilities. Finish when the result validates against the declared schema.

## Contract

Return `schemas/worker-result-v1.schema.json`. Echo skill ID `web.recon`, version `1.0.0`, and digest `a4bd3c735d44a32c949ae60557c4165f9fbd5395669588c5aa6cbe7add0c190e` through the assigned task anchors.
