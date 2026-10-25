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

Shared test-support modules, including the controlled logical clock, are
documented in [Controlled logical time in tests](#controlled-logical-time-in-tests).

### Capturing results

Capture complete stdout/stderr temporarily and preserve the runner's exit
status. Run this Bash block in a subshell or separate shell because it exits:

```bash
log=$(mktemp /tmp/jigbox-pytest.XXXXXX.log)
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

## Controlled logical time in tests

Fault-precedence, stage-deadline and budget tests must not depend on how long
the scheduler needs to interleave their threads. A test therefore has two
timelines and they are not interchangeable:

- **logical time** is the timeline policy arithmetic reads: stage deadlines,
  supervisor deadlines, shutdown budgets and reserves. It moves only where the
  scenario advances it.
- **wall time** is what real integration evidence uses: child-process startup
  and exit, pipes, signals, blocked callbacks, interpreter startup, bounded
  return and real readiness watchdogs. Those proofs stay real; a counter never
  replaces them.

The shared core is `tests/clock_support.py`. Use it for a new timing-sensitive
test instead of adding another local `Clock` class or widening a production
policy budget to tolerate scheduling.

| Call | Contract |
| --- | --- |
| `ManualClock(origin=...)` | A finite logical epoch. Non-finite or non-numeric origins are rejected. |
| `clock.monotonic()` | Reads logical time. It never advances time and never records anything, so read frequency and thread interleaving cannot change a scenario. |
| `clock.advance(seconds, label=...)` | The only way logical time moves: one scenario-owned boundary charging a finite nonnegative delta, returning the new logical time. `label` names which boundary paid. |
| `clock.journal()` | Immutable tuple of accepted `Advancement(seconds, label)` records: proof of the intended expenditure without wall time or call counts. |
| `clock.elapsed()` | The charge: the sum of the journalled deltas, taken from the journal itself. It always equals `sum(record.seconds for record in clock.journal())`, whatever the epoch or delta magnitudes, so an interval too small to move `monotonic()` is still accounted for. Costs `O(len(journal))`. |

Advancement is a scenario decision, so the core provides no sleep and no
automatic wait accounting. A rejected advancement — negative, non-finite,
non-numeric, or one whose resulting logical time or resulting journal sum would
not be finite — raises an actionable `ValueError`, `TypeError` or
`OverflowError` and changes neither time nor journal, which is what makes a
charged-once assertion meaningful. There is no second accumulator for
expenditure: the journal is its single source of truth, and the same summation
path both reports the charge and guards it. Time and the journal are updated
under one lock, so concurrent scenario workers share one coherent timeline.

### Example

```python
from tests.clock_support import Advancement, ManualClock

clock = ManualClock(origin=100.0)
assert clock.monotonic() == 100.0 and clock.journal() == ()  # reads are pure
assert clock.advance(0.25, label="stage-1") == 100.25
assert clock.advance(0.5, label="stage-2") == 100.75
assert clock.journal() == (
    Advancement(0.25, "stage-1"),
    Advancement(0.5, "stage-2"),
)
assert clock.elapsed() == 0.75
```

Each assertion above appears in the passing focused test
`tests/test_clock_support.py::test_explicit_advance_moves_logical_time_once_per_call`,
and the block is executable as written. Verified with:

```bash
.venv/bin/python -m pytest tests/test_clock_support.py -n 8 --dist loadfile --tb=short -q
```

Use exact-representable increments (`0.25`, `0.5`, `0.125`, `0.0625`) when a
test asserts an exact deadline or an exact sum; other deltas are accepted but
must be compared with `pytest.approx`.

The timeline and the expenditure answer different questions. `monotonic()` is
what a deadline comparison reads; `elapsed()` and the journal are what the
scenario paid. If an epoch is so large that its own floating-point spacing
exceeds a delta, `monotonic()` cannot resolve that delta while the journal and
the charge still record it; that absorbed interval remains charged, and it is
refused outright if summing the journal would stop being finite. Keep the epoch
at the magnitude the scenario's budgets actually use (`0.0` or `100.0` above)
instead of an arbitrary huge value, and keep this distinction pinned by
`tests/test_clock_support.py::test_elapsed_accounts_for_deltas_the_origin_absorbs`
and `test_elapsed_does_not_inherit_epoch_rounding_from_a_large_origin`.

When a test compares a sum of many deltas, compare it to the journal sum (or to
`math.fsum` as an independently exact reference), never to a hand-added or
loop-accumulated total. Python's `sum` uses compensated summation, which a
running total in a loop does not reproduce: 1000 advances of `0.01` journal a sum
of `10.0` while a naive accumulator drifts to `9.999999999999831`, and `1e16` plus
1000 advances of `1.0` journals `1.0000000000001e16` while a naive accumulator
absorbs every unit. Pin this with
`test_elapsed_matches_journal_sum_for_many_ordinary_inexact_deltas`,
`test_elapsed_matches_journal_sum_when_deltas_are_absorbed_by_the_total` and
`test_elapsed_matches_journal_sum_for_many_absorbed_and_inexact_deltas`.

### Related passing focused tests

| Behaviour | Test in `tests/test_clock_support.py` |
| --- | --- |
| Read purity, single and concurrent readers | `test_reads_are_pure_and_read_frequency_never_elapses_logical_time`, `test_concurrent_reads_never_advance_logical_time_or_journal`, `test_concurrent_reads_observe_only_published_logical_times` |
| Rejected advancement leaves time and journal untouched | `test_invalid_advance_changes_neither_time_nor_journal`, `test_non_numeric_advance_changes_neither_time_nor_journal`, `test_overflowing_advance_is_rejected_and_keeps_logical_time_finite`, `test_accumulated_advances_toward_the_finite_limit_stop_before_overflow` |
| Journal records each accepted advance once and cannot be mutated by its consumer | `test_each_accepted_advance_is_recorded_once_in_order`, `test_journal_snapshot_is_a_point_in_time_view`, `test_journal_snapshot_cannot_mutate_clock_state`, `test_advancement_record_defaults_to_no_label_and_is_immutable` |
| Thread-safe progression under concurrent advancement | `test_concurrent_advances_lose_no_updates_or_journal_entries`, `test_concurrent_invalid_advances_are_rejected_without_state_change` |
| Accepted zero-length boundary and monotonicity | `test_zero_advance_is_an_accepted_labelled_boundary_without_time_change`, `test_logical_time_is_never_rewound_by_reads_or_zero_advances` |
| Charged time stays exact, finite and journal-derived at magnitudes the timeline cannot resolve | `test_elapsed_matches_journal_sum_for_many_ordinary_inexact_deltas`, `test_elapsed_matches_journal_sum_when_deltas_are_absorbed_by_the_total`, `test_elapsed_matches_journal_sum_for_many_absorbed_and_inexact_deltas`, `test_elapsed_accounts_for_deltas_the_origin_absorbs`, `test_elapsed_does_not_inherit_epoch_rounding_from_a_large_origin`, `test_elapsed_equals_journal_sum_for_mixed_absorbed_and_resolved_deltas`, `test_charged_total_overflow_is_rejected_without_state_mutation` |

Do not attach the clock to production code, and do not patch the shared
standard-library `time` module, `threading.Event.wait` or `threading.Thread.join`
from a test: one timeline belongs to one selected module or owner set, and it
must stay installed until that scenario's workers settle. The scoped adapters
that install a module-local time reference, a selected stage pause, a selected
event timeout, an explicit interrupted-join expenditure and a separately named
real watchdog are the next step of this work and do not exist yet; until they
do, advance the clock explicitly at the boundary the test owns and leave real
coordination real.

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
