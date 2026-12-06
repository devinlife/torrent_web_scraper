# Build queue policy

This project's additions to the SDLC pack's default build queue policy. The queue reads
the default first and this file after it.

- **Ask before the first launch of an issue the pack filed itself.** An issue whose body
  starts with an `<!-- archon-discovery` marker (filed by the discoveries stage) or was
  filed by a split is not launched on its own: ask the maintainer once whether to build
  it, with a recommendation and its expected size. Builds spend the maintainer's
  subscription quota, so the maintainer chooses which filed findings are worth it.
- Once the maintainer answered build, later rounds of that issue continue as the
  default says. An issue a maintainer wrote by hand launches as the default says.
- A draft pull request a cancelled run left on such an issue is continued by the build
  the maintainer approves, or closed when the maintainer declines the issue.
