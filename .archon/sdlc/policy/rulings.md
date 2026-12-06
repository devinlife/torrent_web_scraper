# Rulings

This project's rulings, added to the SDLC pack's default. One entry each: question,
answer, basis.

- **Question:** How does run retention (#9) recover a run left behind by a restart, and
  how is a live run protected?
  **Answer:** Restart recovery stays in `db.connect`. A running row is protected by its
  `running` status. No process-ownership tracking for runs.
  **Basis:** issue #9, Current scope.
- **Question:** How is the compose healthcheck (#13) verified?
  **Answer:** Review verifies compose files by reading them. No YAML-parsing, socket or
  fake-docker tests, and no new test dependencies, for compose or `server.sh`.
  **Basis:** issue #13, Current scope.
- **Question:** May a change add a runtime or dev dependency?
  **Answer:** Only when the issue asks for it.
  **Basis:** maintainer decision.
