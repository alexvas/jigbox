# Spec Delta

## MODIFIED Requirements

### Requirement: Load workspace launcher configuration from constructor-project .env
The system SHALL read launcher defaults from `.env` beneath the selected constructor project directory.

#### Scenario: Loading workspace settings
- **WHEN** `./docker/jigbox.py run` starts
- **THEN** it SHALL parse the selected project's `.env` as simple `KEY=VALUE` pairs
- **AND** SHALL use `WORKSPACE_ROOT` from `.env` unless overridden by `--workspace-root`
- **AND** SHALL NOT read `BASE_PROJECT_DIR` or an installation-root `.env`
