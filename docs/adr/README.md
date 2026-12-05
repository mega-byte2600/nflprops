# Architecture Decision Records

Format: Context → Decision → Consequences → Verification. Status is Proposed, Accepted or
Superseded. Agents follow Accepted ADRs and may propose new ones. Only the owner accepts an ADR.

| # | Title | Status |
|---|---|---|
| [0001](ADR-0001-thin-client-signed-snapshot.md) | Thin iOS client over a server-precomputed snapshot | Accepted |
| [0002](ADR-0002-snapshot-integrity-ed25519.md) | Snapshot integrity: Ed25519 public-key signatures over exact bytes (supersedes HMAC) | Accepted |
| [0003](ADR-0003-statistical-validity-standard.md) | Statistical validity standard and the calibration gate | Accepted |
| [0004](ADR-0004-market-anchor-no-fabricated-lines.md) | Market anchor: real timestamped lines or "illustrative"; edge only vs a de-vigged market | Accepted |
| [0005](ADR-0005-mvp-scope-testflight.md) | MVP scope for TestFlight | Accepted |
| [0006](ADR-0006-ios-build-and-release-pipeline.md) | iOS build verification in CI; the owner archives and uploads | Accepted |
| [0007](ADR-0007-app-store-compliance-posture.md) | App Store and content compliance posture | Accepted |
| [0008](ADR-0008-ux-information-architecture-and-flows.md) | UX: three-tab IA, prop detail flow, natural frequencies + quantile dotplots, accessibility, SUS metrics | Proposed |
| [0009](ADR-0009-dynamic-probabilistic-engine.md) | Dynamic state-space, semi-Markov, particle-filter, and flexible-distribution challenger | Proposed |
