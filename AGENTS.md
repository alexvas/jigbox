# Repository agent rules

## Running tests

Read and follow [docs/testing.md](docs/testing.md) for instructions on running
tests and checks.

## Mandatory green gate

After every major change and before any commit, run `scripts/check-green`
from the repository root and require G on the final candidate state. A major
change is a completed implementation phase or a cohesive behavior/refactor
unit; every commit requires G regardless of size. Changes to checked code,
tests or configuration affecting checks require fresh verification. Staging and
verification-document edits alone do not invalidate checks.

G means zero unresolved Ruff and ty diagnostics, successful full-inventory
format and syntax checks, and the complete mandated parallel pytest passing
with only reviewed environmental/non-applicability skips. Unknown skips and
unexpected xfails/xpasses block acceptance. Preserve every existing required
check, including `scripts/check-dockerfile` when the Dockerfile changes.
Capture complete output temporarily and preserve actual failure statuses.
See [docs/python-checks.md](docs/python-checks.md) for installation, operation,
skip conditions and the independent push/PR CI checks. No hook, automatic
commit or branch-protection configuration is implied by this rule.

## Verification evidence

Store verification results and implementation evidence separately from
specification files, locally under `docs/verification/<change>/`. The entire
`docs/verification/` tree is ephemeral: never stage or commit it, including
summaries, inventories, runbooks, baselines and raw logs. Root Git/Docker ignore
rules and production build-context confinement protect this generic project-local
tree; a local ignore file is not the repository's privacy boundary.

While results are needed, keep the local summary concise and self-contained:
checked revision, presence of local changes, exact commands, relevant
environment, exit statuses, result counts, significant warnings and limitations.
Content and index fingerprints are optional. Staging and verification-document
edits do not invalidate checks. Changes to checked code, tests or configuration
affecting checks require fresh verification; applicability is judged by those
changes, not by index state or fingerprint equality. If source fingerprints are
used, exclude generated verification data. Permanent storage
of old results is not required. After successful archive, offer to clean only
that change's verification directory, with separate explicit confirmation of
the exact path. Never delete automatically, follow symlinks, remove another
change's data or discard a baseline still needed for preservation verification.

Capture complete test stdout/stderr temporarily for failure diagnosis and
summary preparation, preserving the runner's exit status. Full logs need not
be retained permanently or committed; temporary local files or retention-limited
CI artifacts are sufficient. Do not use container-local temporary paths as
durable evidence links. Summarizing logs must not hide failures or warnings,
replace required checks, or turn a nonzero runner status into a passing result.

## Descriptor and stream lifecycle (mandatory)

Any new code that acquires an operating-system descriptor or an already
fd-owning stream MUST name exactly one `docker.filesystem` owner and release
through that owner:

- **raw integer fd** (`os.open`, `os.dup`, `os.pipe`, `tempfile.mkstemp`, or a
  factory returning an fd): adopt it immediately into `OwnedDescriptor`, with
  constructor inputs prepared before the acquisition;
- **directory**: use the `DirectoryDescriptor` capability
  (`open_secure_path`/`adopt` and its child methods);
- **subprocess coordination**: use `docker.process.OwnedProcess.launch`,
  which prepares one internal `OwnedStream` per captured pipe; never compose
  unprotected launch/adoption/readers or independently signal, wait/reap or
  release its borrowed child/pipes;
- **other already fd-owning stream**: adopt it into `OwnedStream`; do not
  also adopt its `fileno()`;
- **Python file object over a raw fd**: use
  `os.fdopen(owner.fd, ..., closefd=False)` and keep the `OwnedDescriptor` as
  the sole release authority.

Never retry a close, never give one fd two owners, and never rely on garbage
collection or a borrowed stream for release. Preserve an active
operation/domain failure over an ordinary close failure, and attempt every
independent release exactly once. Import explicit `docker.filesystem`
submodules, never the aggregate package.

Select configured `StopPolicy` stages at launch, not by overriding shutdown.
Stage work and child waiting share one total shutdown budget and local-cleanup
reserve. Incomplete cleanup retains the same owners and continuation; observe
it through `cleanup_status` / `wait_cleanup`, without retry or new budgets.
Managed action `done` and `cleanup_complete` are separate observations: local
child exit proves neither external-work success nor settled helper resources.
See `docs/process-lifecycle.md`; process/domain policy never belongs in the
filesystem foundation.

Every new acquisition, transfer, wrapper, or cleanup branch MUST add tests for
operation-plus-close failure, sole-close failure, interruption, and repeat
cleanup, plus independent cleanup, handoff, or concurrency where applicable.

See `docs/filesystem-lifecycle.md` for the full contract and executable
examples. Enforcement checks live in `tests/enforcement/`; add new checks
there instead of extending a file list here.
