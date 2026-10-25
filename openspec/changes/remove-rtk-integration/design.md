# Design

## Context

See proposal.md for motivation and the four delta specs for behavior. RTK crosses inventory/model/effective/rendering/update modules, host artifact selection and snapshots, a Dockerfile stage, entrypoint registration, and verification. `jigbox.toml` is the current reviewed source; older names survive in main specs because `rename-project-to-jigbox` is in progress. No current Compose file exists.

There is one user. Previously generated `agent/extensions/rtk.ts` can remain in that user's mounted Pi home after rebuilding the image. Cleanup is part of executing this change once, not a feature for future users.

## Goals / Non-Goals

**Goals:**
- Remove the complete managed RTK graph while preserving remaining tools, artifact integrity, fd isolation and unrelated extension setup.
- Finish with the sole user's known RTK integration leftovers cleaned and the actual result verified.
- Leave maintained product documentation describing only current components, without RTK references.

**Non-Goals:**
- An RTK flag, optional placeholder, replacement compressor, supported migration command, backup/rollback workflow, or published cleanup guide.
- Dedicated tests asserting RTK presence/absence or a migration test suite.
- Cleanup hooks in ordinary build/run/verify, a cache purge, retention changes, or descriptor/process refactoring.
- Editing other active changes, archived history, or unrelated rename/ownership requirements during this planning update.

## Decisions

### 1. Delete the closed RTK dependency graph as one cohesive implementation phase

Remove RTK model/schema entries, effective resolution, projection parsing/serialization, Docker argument mappings, update targets/suggestion blocks and compatibility exports. Remove its reviewed stage from `jigbox.toml` and update affected existing fixtures. After deleting its schema registration, an old entry is simply unknown input. Existing generic closed-schema validation must reject it on exactly the same basis as any unknown stage, extension key, or projection section. Do not add a blacklist, named rejection branch, special diagnostic, compatibility mode, or migration handler.

Remove RTK from selected artifacts, logical-resource names, snapshot filenames/manifests and Dockerfile stage/copy edges. Selected prebuilt inputs become rustup, uv and fd; derived Pi environments/evidence remain separate. Remove entrypoint initialization/telemetry commands and host/container RTK verification expectations without weakening remaining checks. Do not keep conditional best-effort registration: a user-supplied binary must not silently reactivate managed setup.

These edits belong to one phase because removing a required model field before its consumers would break imports or build planning. Atomic tasks do not imply that each intermediate edit is a releasable state. Reject optional RTK stubs as a way to disguise an incomplete graph removal.

### 2. Adapt existing verification instead of creating removal-specific tests

Update existing inventory, projection, orchestration, snapshot, update-provider, entrypoint and verification fixtures/expectations for the remaining functionality. Retarget existing generic artifact integrity/change/cache tests from RTK to fd where applicable; retain the behavior they originally protected. Remove RTK-only feature assertions that no longer describe a supported feature. Do not replace them with assertions that RTK is absent, new RTK doubles, sentinel images, or a migration rehearsal suite.

Adapt `scripts/validate-phase5` to fd-based tamper and cache-boundary verification, preserving rustup/uv/Pi/OpenSpec independence. Existing full checks and actual build/startup remain required. One-time inspection of the implemented source and the user's cleanup result is implementation verification, not a permanent RTK test.

For the required RED → GREEN phase structure, RED establishes the actual before-state or runs affected existing tests with their intended remaining-tool expectations. It need not invent a failing RTK absence test. A passing baseline is recorded as such, not relabelled as a failure.

### 3. Execute one-time cleanup, provide exact manual residual commands, verify

During apply, identify the actual Pi home used by the user and its host/container mount mapping before changing files. Do not assume that the agent's `$HOME` is the user's host home. Inspect only that selected Pi home for the generated `agent/extensions/rtk.ts`, other confirmed RTK integration files, and explicit loading references. Record an exact target list. Do not classify arbitrary files by a broad `*rtk*` deletion glob.

Perform cleanup automatically where the implementer's execution environment has access: delete the identified integration file(s) and remove only confirmed explicit RTK loading references from settings. This is an execution-time operation, not code shipped in the repository. Preserve unrelated files and settings. Do not follow symlinks to delete their targets, recursively delete the agent/extensions directory, or rewrite settings whose meaning is unclear. Ask for the exact intended target when identity/ownership or shared settings are ambiguous.

For inaccessible host files or permissions, give the user concrete quoted commands against the discovered exact paths, through the conversation rather than product docs. For a verified standard layout this can be a single `rm -- "$HOME/.pi/agent/extensions/rtk.ts"`, but only when that `$HOME` is explicitly the user's selected host home. Do not invent a path or provide a recursive wildcard command. State which machine must execute each command and request its result. If no inaccessible leftovers remain, say that manual cleanup is unnecessary rather than fabricating commands.

Verify the same target list after automatic/manual cleanup: identified integration files removed, confirmed explicit RTK loading references removed, unrelated settings intact. Restart Pi with the cleaned actual home and inspect its reported extension loading/startup result. Do not infer successful cleanup solely from deleting one guessed file. If host results cannot be observed directly, require user-supplied output; leave cleanup incomplete until it establishes the final state. No backup or rollback mechanism is required.

Alternative: a reusable documented migration with tests. Rejected as unnecessary for the sole user. Alternative: recurring entrypoint cleanup. Rejected because cleanup belongs only to execution of this change.

### 4. Remove product-documentation references, leave retention unchanged

Update `README.md`, `README.en.md`, `README.zh.md` and any other maintained product documentation to remove RTK from component lists and descriptions. Do not add RTK migration, cleanup, obsolete-inventory or cache explanations there. Planning/spec history and ephemeral implementation evidence may name RTK; they are not product documentation.

No special cache cleanup is needed. Ordinary committed-generation cleanup may remove a superseded RTK blob and existing TTL may remove an abandoned blob. Do not purge the cache, change retention, or promise indefinite retention. One-time Pi integration cleanup is not cache cleanup.

### 5. Describe only the current system in capability specifications

The four delta-spec files contain no RTK references. They remove obsolete concepts rather than replacing them with negative requirements about acquisition, runtime availability, cache retention, unknown RTK fields, or one-time cleanup. Existing generic unknown-input validation remains authoritative and needs no dependency-specific requirement. Operational cleanup remains solely in this change's design/tasks.

OpenSpec's MODIFIED operation rejects omitted existing scenarios. For the four requirement blocks containing obsolete integration/release scenarios, use explicit REMOVED old requirements plus ADDED current requirements with distinct descriptive headers. Retain every unrelated scenario in the replacement blocks. This deliberately withdraws obsolete scenarios without carrying their names or special cases into the target specs, and without bypassing validation or rewriting main specs during planning.

### 6. Keep overlapping changes unchanged until separately approved

`add-locked-image-owned-pi-extensions` and `rename-project-to-jigbox` retain overlapping RTK requirements. Record the conflict and reconcile their plans in a separate approved planning update before applying/archiving those conflicting blocks. This change removes RTK; later overlapping work must not restore it. Implementation does not authorize editing specifications beyond task completion boxes.

## Risks / Trade-offs

- [Agent home differs from mounted user home] → Establish the actual host/container mapping and exact cleanup targets before deletion; provide host-side commands when access is unavailable.
- [Custom/shared settings are damaged by blanket cleanup] → Remove only identified RTK files/references; ambiguous targets require clarification, not broad deletion or settings replacement.
- [Old extension remains loaded] → Verify the actual cleaned home and restart Pi; final acceptance waits for any manual residual cleanup output.
- [Removing tests accidentally drops remaining-tool coverage] → Retarget generic artifact checks to fd and retain the complete green gate; do not create dedicated absence tests.
- [Pending plans restore RTK] → Carry forward separate plan reconciliation before their conflicting blocks are applied/archived.

## Execution and Verification Plan

1. Complete the graph removal, existing-test adaptation and product-doc cleanup as one cohesive phase, then require the host Dockerfile check and G.
2. Discover the sole user's actual integration leftovers; clean accessible exact targets, supply manual residual commands if needed, and verify the final state before startup acceptance.
3. Build and run the resulting image through supported constructor commands; exercise remaining tools/extensions and the adapted fd integrity/cache procedure on the Docker-capable host.
4. Require final `scripts/check-dockerfile` and `scripts/check-green` on the final source state. Capture complete output and actual statuses under `docs/testing.md` rules. Store local source-bound evidence under `docs/verification/remove-rtk-integration/`, never in product documentation or committed artifacts. Unavailable host/cleanup proof remains blocked rather than assumed successful.
