# Running tests and checks

Run commands from the repository root. This is the canonical test-running guide
for this project; README files and agent instructions should link here instead
of maintaining their own commands.

## Python tests

Use the project virtual environment with `pytest` and `pytest-xdist` installed.
If these test-runner dependencies are missing, install them with:

```bash
.venv/bin/python -m pip install pytest pytest-xdist
```

The default local full-suite command uses eight workers, distributing whole files:

```bash
.venv/bin/python -m pytest tests -n 8 --dist loadfile --tb=short -q
```

`scripts/check-green` defaults to eight workers locally. The CI workflow sets
`GREEN_CHECKS_WORKERS=2` for its two-core runner, changing only pytest parallelism,
not the suite or other checks. `GREEN_CHECKS_WORKERS` accepts any integer from
`1` through `1024` (inclusive); invalid values fail before checks run.
To reproduce the CI gate locally, run `GREEN_CHECKS_WORKERS=2 scripts/check-green`.

For a focused enforcement-only check (not a substitute for the full suite):

```bash
.venv/bin/python -m pytest tests/enforcement -n 8 --dist loadfile --tb=short -q
```

The ordinary suite does not invoke Docker, but its local HTTPS/npm research
fixtures execute **Node 24.18.0 and npm 11.16.0**. Use the project image or
provision that Node version with your host's version manager, then install and
verify the reviewed npm version:

```bash
npm install --global npm@11.16.0
node --version                         # must report v24.18.0
npm --version                          # must report 11.16.0
```

CI provisions both explicitly; the runner's preinstalled Node/npm are not
assumed suitable. These are test-environment prerequisites, not changes to the
managed image inventory. Corporate CA tests use public test certificates and
must not require a developer's ignored `.docker-local` trust bundle.

The tests use unittest-compatible cases. The parallel
runner requires pytest and pytest-xdist; do not use serial `unittest discover`
as the default. If a task explicitly requires `unittest discover`, run that
command as well: pytest does not replace an explicitly required verification.

### Capturing results

Capture complete stdout/stderr temporarily and preserve the runner's exit
status. Run this Bash block in a subshell or separate shell because it exits:

```bash
log=$(mktemp /tmp/docker-constructor-pytest.XXXXXX.log)
.venv/bin/python -m pytest tests -n 8 --dist loadfile --tb=short -q \
  >"$log" 2>&1
status=$?
printf 'Temporary full test log: %s\nExit status: %s\n' "$log" "$status"
tail -n 80 "$log"
exit "$status"
```

Keep the complete log available while diagnosing failures and preparing the
verification summary. If the tail is insufficient, read the complete log or
extract the failure section:

```bash
awk '/^=+ (FAILURES|ERRORS) =+/{show=1} show' "$log"
```

Never use a filtered pipeline such as `... | grep "FAIL:"` as verification:
it hides errors and the final summary, and its exit status is not the runner's
status. Every nonzero runner status means unsuccessful verification. Do not
exclude failures or suppress warnings to claim success.

Keep verification data locally under `docs/verification/<change>/`, separate
from specifications. This whole tree is ephemeral and Git-ignored, excluded
from source fingerprints and Docker build contexts; never stage or commit any
of it, including summaries and inventories. Root `.gitignore`/`.dockerignore`
provide repository defaults, and production confinement protects the selected
project's generic verification tree against Docker ignore re-inclusion and
Dockerfile-specific precedence. A build context rooted within that tree is
rejected; no private payload needs to be read to enforce exclusion.

Verification protection additionally requires `docs/verification` and every
existing ancestor (including `docs`, the selected project and higher ancestors)
to be real directories, never symlinks, including dangling links. Planning
inspects metadata root-to-leaf without following links, before build effects
or context transmission. Non-directory entries and inspection errors fail
closed with `ConfinementError`; missing directories are allowed, but do not
skip inspection of their existing ancestors or remove the forced exclusion.
An external symlink target is not an alternative protected location: the
selection is rejected even when that target lies inside the chosen context.
This restriction is specific to verification protection; existing configuration
and Dockerfile symlink behavior is unchanged. This planning-time validation
is not a lock against concurrent filesystem replacement.

Forced exclusions are literal context-relative Docker ignore paths, not patterns.
Planning rejects a leading `#`, `!` or Unicode BOM, glob/escape syntax (`*`, `?`, brackets,
backslash), line breaks and boundary whitespace rather than risk Docker treating
an exclusion as a comment, negation, wildcard or injected rule. This includes
project-directory prefixes introduced by ancestor contexts. No guessed escaping
or external-target alternative is used. Ordinary interior spaces, Unicode and
interior `#`/`!` remain literal. A special character outside the context-relative
protected entry (for example, in the context root name) is not itself rejected.
Constructed plans are checked again by the rule emitter and before generated
confinement state is allocated. Existing user rules and Dockerfile-specific
precedence remain unchanged; validated forced exclusions are appended last.

While verification is needed, retain a self-contained local summary: checked
revision or source-state fingerprint, exact commands, relevant environment,
exit statuses, result counts, significant warnings and limitations. Historical
results apply only to their checked source state; source changes require fresh
checks. No permanent storage or commit of summaries/full logs is required.
After a successful archive, the workflow may offer cleanup of the exact change
subdirectory; deletion requires separate explicit confirmation. Pending
preservation comparisons protect their baseline. Cleanup is optional and never
removes other changes' data or follows symlinks. After removal, rerun checks
when proof is needed again; a missing log is not a passing result. Do not use
temporary container-local paths as permanent evidence dependencies.

### Verification archive cleanup contract

This maintained document is the durable authority for verification cleanup;
generated archive prompts/skills are workflow adapters, not its source of truth.
After successful archive, offer **Keep** (default) or separately confirmed
removal of the original change's exact local verification directory. Archive
approval is not deletion permission. Never commit verification data or move it
into the OpenSpec archive.

Determine the implementation repository independently of any standalone planning
store. Use only `<implementation-root>/docs/verification/<original-change-name>/`,
not the dated archive path or store root; if the implementation root is unknown,
ask or skip cleanup. Show the exact full target and obtain separate explicit
confirmation before deleting. Validate that it is a real directory beneath the
verified implementation repository's `docs/verification/`, with no symlinked or
ambiguous candidate/ancestors. Protect every baseline still needed for a pending
preservation comparison, even if archive proceeded with incomplete tasks.
Never sweep other changes, use broad masks or force deletion. A missing directory
is a no-op; cleanup outcome is separate from archive success. Missing old data
requires fresh checks when proof is needed again, not an assumed passing result.

`openspec init/update` may overwrite generated instruction files from the
installed CLI's workflow templates, regardless of their recorded `generatedBy`
version. Reapply the custom step-7 block and its reference to this maintained
contract in **both** `.pi/prompts/opsx-archive.md` and
`.pi/skills/openspec-archive-change/SKILL.md` after regeneration. Review the
regenerated workflow for coherence; do not merely bump generator metadata or
weaken the enforcement test. Before using the regenerated archive workflow, run:

```bash
.venv/bin/python -m pytest tests/enforcement/test_ephemeral_verification_policy.py -n 8 --dist loadfile --tb=short -q
```

Missing cleanup markers or boundaries must produce an actionable assertion naming
the affected file and this recovery procedure, never an indexing failure. The
full green-gate rule still applies after a completed change and before commits.

### Type checks

Run the type checker independently of the Python tests and preserve its exit
status:

```bash
scripts/check-types
```

This checks maintained production modules under `docker/` using the Python 3.14
semantics configured in `pyproject.toml`. Run it in the project image, which
provides `ty` and the intended Python installation.

### Python source checks

The shared lint, format and syntax-compilation checks run over one inventory of
repository-owned Python source. Installation, exact commands, source-selection
rules and the temporary migration-backlog distinction are documented in
[python-checks.md](python-checks.md).

## Docker image tests

Changes that modify the Dockerfile must be checked on the host, from the
repository root, using the Hadolint-based script:

```bash
scripts/check-dockerfile
```

The script requires Docker, which is available on the host but not inside the
container where the agent runs. It uses the immutably pinned official Hadolint
image; Hadolint is not installed through Python.

Python tests do not replace this check. Preserve the script's exit status and
report any failure. If the host-side check cannot be run, explicitly report it
as not performed rather than claiming successful verification.
