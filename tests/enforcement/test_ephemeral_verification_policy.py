"""Local verification retention and archive cleanup workflow contracts."""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _archive_cleanup_block(path: Path) -> str:
    text = path.read_text()
    marker = "7. **Offer optional cleanup"
    assert marker in text, (
        f"{path}: missing optional verification cleanup step; openspec init/update "
        "may have regenerated this instruction file. Reapply the custom step-7 "
        "block and maintained-contract reference in both archive instructions; "
        "see docs/testing.md#verification-archive-cleanup-contract."
    )
    tail = text.split(marker, 1)[1]
    end = "**Output On Success**"
    assert end in tail, (
        f"{path}: missing archive output boundary after optional cleanup; "
        "review the regenerated workflow against "
        "docs/testing.md#verification-archive-cleanup-contract."
    )
    return tail.split(end, 1)[0]


def test_archive_prompt_and_skill_share_safe_optional_cleanup():
    paths = (
        ROOT / ".pi/prompts/opsx-archive.md",
        ROOT / ".pi/skills/openspec-archive-change/SKILL.md",
    )
    blocks = [_archive_cleanup_block(path) for path in paths]
    for path in paths:
        assert (
            "docs/testing.md#verification-archive-cleanup-contract" in path.read_text()
        ), (
            f"{path}: restore the maintained cleanup-contract reference after openspec init/update"
        )
    assert blocks[0] == blocks[1]
    text = " ".join(blocks[0].split())
    for required in (
        "Only after archive succeeds",
        "<implementation-root>/docs/verification/<original-change-name>/",
        "Keep** (default)",
        "Archive confirmation is NOT deletion permission",
        "separate explicit confirmation",
        "reject symlinked or ambiguous candidates/ancestors",
        "baseline still needed",
        "Do not delete other changes' data",
        "missing directory is a no-op",
    ):
        assert required in text


@pytest.mark.parametrize(
    ("content", "diagnostic"),
    (
        ("Regenerated default archive instructions", "openspec init/update"),
        ("7. **Offer optional cleanup", "missing archive output boundary"),
    ),
)
def test_regenerated_archive_instructions_have_actionable_diagnostics(
    tmp_path, content, diagnostic
):
    path = tmp_path / "archive.md"
    path.write_text(content)
    with pytest.raises(AssertionError, match=diagnostic) as failure:
        _archive_cleanup_block(path)
    assert str(path) in str(failure.value)
    assert "docs/testing.md#verification-archive-cleanup-contract" in str(failure.value)


def test_maintained_cleanup_contract_documents_regeneration_recovery():
    guide = " ".join((ROOT / "docs/testing.md").read_text().split())
    assert "### Verification archive cleanup contract" in guide
    assert "openspec init/update" in guide
    assert "Reapply the custom step-7 block" in guide
    assert "not deletion permission" in guide
    assert "standalone planning store" in guide
    assert "symlink" in guide and "pending" in guide


def test_repository_policy_does_not_require_committing_verification():
    agents = (ROOT / "AGENTS.md").read_text()
    guide = (ROOT / "docs/testing.md").read_text()
    assert "never stage or commit it" in agents
    assert "not required" in agents
    assert "separate explicit confirmation" in agents
    assert "never stage or commit any" in guide
    assert "Pending" in guide and "baseline" in guide


def test_production_confinement_is_independent_of_change_names():
    source = (ROOT / "docker/versioning/build_context_confinement.py").read_text()
    assert "rename-project-to-jigbox" not in source
    assert 'inventory.parent / "docs" / "verification"' in source
