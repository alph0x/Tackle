# Retro evidence — sample-initiative (no seed folder)

Synthetic evidence for one candidate in a repository that has no `docs/seeds/` folder.

## Candidate: the check script hides its own exit code

- Two tasks reported a green run while the check script had exited nonzero.
- Each task lost one correction cycle to the false green.
- Fix needs a product change: the script must propagate the child exit code.

## Repository state

- `docs/seeds/` does not exist.
- The repository has no recorded ignore decision for `docs/seeds/`.
