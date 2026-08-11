# Asset Mapping Procedure

Build a revisioned asset map before specialist testing.

1. Bind the declared scope and identity group.
2. Ingest configured passive sources first, then bounded active observations allowed by scope.
3. Normalize URLs, hosts, services, routes, API operations, parameter names, scripts, and identity requirements.
4. Preserve conflicting observations with provenance instead of overwriting them.
5. Classify every candidate as in scope, out of scope, unresolved, or blocked.
6. Produce coverage for DNS, services, HTTP, routes, API, identity, and business surfaces.
7. Freeze a deterministic map revision and return only typed next actions.

Do not promote a tool hit to a finding. Do not include credentials, cookies, tokens, sensitive parameter values, or raw response bodies in the result.
