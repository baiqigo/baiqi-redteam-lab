# Web Recon Procedure

1. Load the assigned scope and known observations. Finish when every request candidate is shown to be inside the scope snapshot.
2. Capture one bounded baseline per entry point, then map routes and client-visible API references from those artifacts. Finish when each observation links to a source artifact.
3. Normalize technologies, endpoints, methods, parameters, redirects, and blockers. Finish when duplicates collapse to stable entity keys.
4. Return a typed WorkerResult with graph relations and the smallest useful next capabilities. Finish when the result validates against the declared schema.
