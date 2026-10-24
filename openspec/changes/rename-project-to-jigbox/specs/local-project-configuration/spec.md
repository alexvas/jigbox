# Spec Delta

## MODIFIED Requirements

### Requirement: Resolve one project-local configuration companion
The system SHALL resolve `jigbox.local.toml` directly beneath the selected constructor project directory as the sole machine-local configuration companion. It SHALL NOT resolve the companion from the tool installation, an ancestor directory, a workspace, or a custom inventory basename. The companion MAY be absent, and consumers SHALL apply their domain-owned defaults without requiring its creation.

#### Scenario: Resolving the selected project's companion
- **WHEN** a constructor project directory is selected from CWD or explicit `--project-directory`
- **THEN** the local companion SHALL be `<project-directory>/jigbox.local.toml`
- **AND** no other directory or basename SHALL be searched

#### Scenario: Local companion is absent
- **WHEN** the selected project has no `jigbox.local.toml`
- **THEN** local configuration resolution SHALL succeed with domain-owned defaults
- **AND** SHALL NOT create the companion
