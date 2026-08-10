# Evidence Verifier Procedure

1. Resolve every artifact inside the Case evidence boundary. Finish when path, size, and SHA-256 match or the artifact is rejected.
2. Trace each claim to its producing task, run, revision, and observation. Finish when every accepted claim has a complete provenance chain.
3. Apply redaction and reproducibility requirements. Finish when credential-bearing evidence is rejected or represented only by a redacted classification.
4. Return promotion decisions for each claimed graph edge and proof condition. Finish when no claim remains implicit.
