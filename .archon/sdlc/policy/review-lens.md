# Review lens conduct

This project's additions to the SDLC pack's default review lens conduct. A lens reads
the default first and this file after it.

- **Blocking is for defects.** Block only on a defect the change introduces or makes
  reachable, an unmet contract item (acceptance or outcome), a broken invariant, or a
  claim the change makes false. As in the default, such a defect counts even when the
  contract never named it.
- **A missing test blocks only in two cases:** it is an acceptance item, or the change
  adds a branch or behaviour that has no test at all.
- **Drift guards do not block.** A test that would only catch a future edit drifting
  (config text staying in sync, a hypothetical later change) is a non-blocking
  suggestion, not a finding.
- **New test infrastructure does not block.** New dependencies, fake binaries, sockets
  or servers, and parsers beyond what acceptance names are a non-blocking suggestion
  or a discovery.
- **Proportionality.** A finding's correction must not be bigger than the issue. When
  the only fix is new machinery the issue does not name, record a discovery (relation
  `scope_conflict` when it applies) instead of blocking.
- **Pre-existing behaviour the change does not alter is a discovery, never a blocker.**
