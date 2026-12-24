"""Every tracked input a container reads must survive the build context.

Twice now an image has shipped without a file the model reads -- the social
inputs under ``presidio/data/`` (PKG-02) and the VSP series the admissibility
gate scores against (PKG-03) -- and both times the repair enumerated the one
file that broke, so the next untracked-by-any-test input was free to go
missing. Enumeration is the defect: it tests the files we already know about.

The tracked source tree is the enumeration. Git already separates the model's
inputs from its outputs: an input is committed because a run needs it, a result
is committed because a run produced it. So the invariant here is a difference of
two sets rather than a list of files -- every git-tracked file under a directory
an image ``COPY``s reaches the image, except the result artifacts and viewer
assets named in ``NON_INPUTS`` with a reason. A new data file is covered on the
day it is committed, and the only way to drop one is to write it down here.
"""

from __future__ import annotations

import ast
import re
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent

IMAGES = (
    REPO_ROOT / "Dockerfile",
    REPO_ROOT / "deploy" / "aws" / "Dockerfile.design",
    REPO_ROOT / "deploy" / "aws" / "Dockerfile.analysis",
    REPO_ROOT / "deploy" / "aws" / "Dockerfile.campaign",
)

# COPY --from=<stage> and COPY --from=<n> name a prior build stage. Anything
# with a registry slash, tag colon, or digest marker is an external image.
_COPY_FROM = re.compile(r"--from=(\S+)")
_SHA256_DIGEST = re.compile(r"@sha256:[0-9a-f]{64}$")

# Tracked files a container is meant to run without: simulation output committed
# as a record, and assets only the dashboard renders. Each entry must still match
# something, so a stale exclusion cannot sit here shielding a future input.
NON_INPUTS: tuple[tuple[str, str], ...] = (
    ("telemetry_buffer/.gitkeep", "keeps the output directory in git"),
    ("telemetry_buffer/observation_model/*.json", "screen and gate results"),
    ("telemetry_buffer/observation_model/*.md", "analysis notes"),
    ("telemetry_buffer/observation_model/*.txt", "captured probe stdout"),
    ("telemetry_buffer/observation_model/post*_anchor_pilot_*/**", "pilot reports"),
    ("telemetry_buffer/ww_assay/**", "wastewater assay run output and fits"),
    ("telemetry_buffer/ww_test/**", "wastewater probe output"),
    ("telemetry_buffer/portout*/**", "port-call run output"),
    ("telemetry_buffer/postfix_pilot/**", "pilot run output"),
    ("telemetry_buffer/v4_results/**", "campaign v4 run output"),
    ("telemetry_buffer/flu_rhythm_ab/**", "FLU-RHYTHM-01 witness + canary evidence"),
    ("telemetry_buffer/flu_present_ab/**", "FLU-PRESENT-RESCORE-01 scored result artifact"),
    ("telemetry_buffer/gui_probe/**", "dashboard GUI test fixture"),
    ("telemetry_buffer/info_suppress_probe_20200205.json", "probe output record"),
    ("telemetry_buffer/covid_quar_suppression_v1_readout.json", "DP-BELIEF-01-D4 campaign readout record"),
    ("telemetry_buffer/noro_explorer_reconstruction_01/**", "Explorer reconstruction campaign readout record"),
    ("telemetry_buffer/noro_explorer_reconstruction_posthand_01/**", "post-hand Explorer reconstruction campaign readout record"),
    ("telemetry_buffer/noro_paper1_joint_eval_01/**", "Paper-1 joint-eval campaign readout record"),
    ("telemetry_buffer/explorer_secondary_bottleneck/**", "Explorer bottleneck diagnostic readout record"),
    ("telemetry_buffer/explorer_pr10_diag/**", "PR-10 Explorer diagnostic readout record"),
    ("data/platforms/*/deck_blueprint_bg.png", "dashboard deck art"),
    ("data/platforms/*/deck_hull.png", "dashboard deck art"),
    ("data/platforms/*/deck_graphics.geojson", "dashboard deck geometry"),
)


def _pattern_regex(pattern: str) -> re.Pattern[str]:
    """A Docker-style path pattern: ``*`` stays within one path segment."""
    escaped = re.escape(pattern.rstrip("/"))
    escaped = escaped.replace(r"\*\*", ".*").replace(r"\*", "[^/]*")
    return re.compile(rf"^{escaped}(/.*)?$")


def _dockerignore_rules() -> list[tuple[bool, re.Pattern[str]]]:
    rules: list[tuple[bool, re.Pattern[str]]] = []
    text = (REPO_ROOT / ".dockerignore").read_text(encoding="utf-8")
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        rules.append((line.startswith("!"), _pattern_regex(line.lstrip("!"))))
    return rules


def _dockerignored(relative: str) -> bool:
    """Whether the build context drops ``relative`` (last matching rule wins)."""
    ignored = False
    for negated, regex in _dockerignore_rules():
        if regex.match(relative):
            ignored = not negated
    return ignored


def _copied_directories(dockerfile: Path) -> list[str]:
    """The build-context directories this image copies wholesale."""
    copied: list[str] = []
    for raw in dockerfile.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line.startswith("COPY ") or "--from=" in line:
            continue
        copied.extend(part for part in line.split()[1:-1] if part.endswith("/"))
    return copied


def _tracked_files() -> list[str]:
    if not (REPO_ROOT / ".git").exists():
        pytest.skip("git metadata absent in exported source snapshot")
    listing = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return [entry for entry in listing.stdout.split("\0") if entry]


def _declared_non_input(relative: str) -> bool:
    return any(
        _pattern_regex(pattern).match(relative) for pattern, _ in NON_INPUTS
    )


def _dropped_under(directories: list[str]) -> list[str]:
    return [
        path
        for path in _tracked_files()
        if any(path.startswith(directory) for directory in directories)
        and _dockerignored(path)
    ]


@pytest.mark.parametrize("dockerfile", IMAGES, ids=lambda path: path.name)
def test_no_tracked_input_is_dropped_from_an_image(dockerfile: Path) -> None:
    surprises = [
        path
        for path in _dropped_under(_copied_directories(dockerfile))
        if not _declared_non_input(path)
    ]
    assert not surprises, (
        f"{dockerfile.name} copies these tracked files' directories but "
        f".dockerignore drops them: {surprises}. Either re-admit them with a "
        "'!' rule or declare them in NON_INPUTS with a reason."
    )


@pytest.mark.parametrize("pattern", [pattern for pattern, _ in NON_INPUTS])
def test_every_declared_non_input_still_matches_something(pattern: str) -> None:
    directories = sorted(
        {
            directory
            for dockerfile in IMAGES
            for directory in _copied_directories(dockerfile)
        },
    )
    regex = _pattern_regex(pattern)
    assert any(
        regex.match(path) for path in _dropped_under(directories)
    ), f"{pattern} matches no dropped tracked file; delete the exclusion"


def test_a_new_input_beside_a_result_is_caught() -> None:
    """The check must fail on the file class that has now failed twice.

    A CSV committed beside the gate's series is an input by construction, and
    the ``telemetry_buffer/*`` rule drops it; ``NON_INPUTS`` admits results by
    suffix, so it must not admit this one.
    """
    candidate = "telemetry_buffer/observation_model/vsp_new_series.csv"
    assert _dockerignored(candidate)
    assert not _declared_non_input(candidate)


def test_the_gates_scoring_series_reaches_the_design_image() -> None:
    series = "telemetry_buffer/observation_model/vsp_outbreak_series.csv"
    assert (REPO_ROOT / series).is_file()
    assert not _dockerignored(series)
    assert "telemetry_buffer/" in _copied_directories(
        REPO_ROOT / "deploy" / "aws" / "Dockerfile.design",
    )


def test_the_ignore_matcher_reads_docker_rules_as_docker_does() -> None:
    assert _dockerignored("telemetry_buffer/observation_model/local_merged.json")
    assert _dockerignored("third_party/contamx/bin/contamx3")
    assert not _dockerignored("telemetry_buffer/observation_model/admissible_region.py")
    assert not _dockerignored("engines/transmission_core.py")


@pytest.mark.parametrize("dockerfile", IMAGES, ids=lambda path: path.name)
def test_all_production_dockerfiles_pin_determinism_and_source_hashes(
    dockerfile: Path,
) -> None:
    """ADV-065 / ADV-046: all 4 production Dockerfiles pin determinism, BLAS, and tree hashes."""
    content = dockerfile.read_text(encoding="utf-8")
    for env_pin in (
        "PYTHONHASHSEED=1",
        "OPENBLAS_NUM_THREADS=1",
        "OMP_NUM_THREADS=1",
        "MKL_NUM_THREADS=1",
        "OPENBLAS_CORETYPE=NEHALEM",
        "NPY_DISABLE_CPU_FEATURES=",
        "ENGINE_GIT_SHA=",
    ):
        assert env_pin in content, f"{dockerfile.name} missing {env_pin}"
    assert (
        "write_engine_tree_sha256.py /app /etc/crusher_engine_tree_sha256" in content
    ), f"{dockerfile.name} must bake /etc/crusher_engine_tree_sha256"
    if dockerfile.name == "Dockerfile.campaign":
        assert "ARG OVERLAY_TREE_SHA256=" in content
        assert "ARG ALLOW_UNPINNED_OVERLAY=0" in content
        assert "OVERLAY_TREE_SHA256=" in content
        assert "/etc/crusher_engine_tree_sha256" in content
        assert '"${BASE_TREE_SHA256}" != "${OVERLAY_TREE_SHA256}"' in content
        assert '"${ENGINE_TREE_SHA256}" != "${OVERLAY_TREE_SHA256}"' not in content
        assert "ENGINE_TREE_SHA256=${OVERLAY_TREE_SHA256}" not in content
        assert "git rev-parse HEAD^{tree}" not in content
    else:
        assert "ENGINE_TREE_SHA256=" in content, f"{dockerfile.name} missing ENGINE_TREE_SHA256="
        assert "write_engine_tree_sha256.py" in content
        assert re.search(
            r"^FROM\s+\S+@sha256:[0-9a-f]{64}\b",
            content,
            flags=re.MULTILINE,
        ), f"{dockerfile.name} must pin its base image with @sha256:<64 hex>"


def test_analysis_dockerfile_pins_cmdstan_version_and_verifies_install() -> None:
    """ADV-065: Dockerfile.analysis must pin CmdStan version matching ENV CMDSTAN."""
    content = (REPO_ROOT / "deploy" / "aws" / "Dockerfile.analysis").read_text(
        encoding="utf-8",
    )
    assert "ARG CMDSTAN_VERSION=2.39.0" in content
    assert "CMDSTAN=/opt/cmdstan/cmdstan-${CMDSTAN_VERSION}" in content
    assert "version=os.environ['CMDSTAN_VERSION']" in content
    assert 'test -d "${CMDSTAN}"' in content


def _all_dockerfiles() -> tuple[Path, ...]:
    """Every Dockerfile in the repository, including campaign overlays."""
    overlays = sorted((REPO_ROOT / "deploy" / "aws").glob("Dockerfile.*"))
    return (REPO_ROOT / "Dockerfile", *overlays)


def _copy_from_refs(dockerfile: Path) -> list[str]:
    refs: list[str] = []
    for raw in dockerfile.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line.startswith("COPY "):
            continue
        match = _COPY_FROM.search(line)
        if match:
            refs.append(match.group(1))
    return refs


def _is_external_copy_from(ref: str) -> bool:
    """True when ``COPY --from=`` names a registry image rather than a stage."""
    if ref.isdigit():
        return False
    return "/" in ref or ":" in ref or "@" in ref


def _unpinned_external_copy_from(dockerfile: Path) -> list[str]:
    return [
        ref
        for ref in _copy_from_refs(dockerfile)
        if _is_external_copy_from(ref) and _SHA256_DIGEST.search(ref) is None
    ]


@pytest.mark.parametrize(
    ("ref", "external"),
    (
        ("analysis", False),
        ("0", False),
        ("builder-1", False),
        ("ghcr.io/astral-sh/uv:0.7.9", True),
        (
            "ghcr.io/astral-sh/uv:0.7.9@sha256:"
            "563b73ab264117698521303e361fb781a0b421058661b4055750b6c822262d1e",
            True,
        ),
        ("python:3.11-slim", True),
    ),
)
def test_copy_from_classifier_separates_stages_from_images(
    ref: str,
    external: bool,
) -> None:
    assert _is_external_copy_from(ref) is external


def test_unpinned_external_copy_from_is_detected() -> None:
    pinned = (
        "ghcr.io/astral-sh/uv:0.7.9@sha256:"
        "563b73ab264117698521303e361fb781a0b421058661b4055750b6c822262d1e"
    )
    assert _SHA256_DIGEST.search("ghcr.io/astral-sh/uv:0.7.9") is None
    assert _SHA256_DIGEST.search(pinned) is not None
    truncated = "ghcr.io/astral-sh/uv:0.7.9@sha256:563b73ab"
    assert _SHA256_DIGEST.search(truncated) is None


@pytest.mark.parametrize("dockerfile", _all_dockerfiles(), ids=lambda path: path.name)
def test_external_copy_from_images_are_digest_pinned(dockerfile: Path) -> None:
    """ADV-065 follow-up: every external COPY --from= image carries @sha256:."""
    unpinned = _unpinned_external_copy_from(dockerfile)
    assert not unpinned, (
        f"{dockerfile.relative_to(REPO_ROOT)} has unpinned COPY --from= "
        f"image references: {unpinned}"
    )
def _extract_campaign_tree_sha_gate_script() -> str:
    """Extract the OVERLAY_TREE_SHA256 RUN gate block verbatim from Dockerfile.campaign."""
    lines = (REPO_ROOT / "deploy" / "aws" / "Dockerfile.campaign").read_text(
        encoding="utf-8",
    ).splitlines()
    start = next(
        idx
        for idx, line in enumerate(lines)
        if line.startswith('RUN if [ "${OVERLAY_TREE_SHA256}"')
    )
    block: list[str] = []
    for line in lines[start:]:
        stripped = line[4:] if not block else line
        block.append(stripped.rstrip("\\").strip())
        if not line.rstrip().endswith("\\"):
            break
    return " ".join(block)


def _run_campaign_gate(
    baked_file: Path,
    *,
    overlay_sha: str,
    allow_unpinned: str = "0",
    env_tree_sha: str = "unknown",
) -> subprocess.CompletedProcess[str]:
    script = _extract_campaign_tree_sha_gate_script().replace(
        "/etc/crusher_engine_tree_sha256",
        str(baked_file),
    )
    return subprocess.run(
        ["/bin/sh", "-c", script],
        env={
            "PATH": "/usr/bin:/bin",
            "OVERLAY_TREE_SHA256": overlay_sha,
            "ALLOW_UNPINNED_OVERLAY": allow_unpinned,
            "ENGINE_TREE_SHA256": env_tree_sha,
        },
        capture_output=True,
        text=True,
        check=False,
    )


def test_campaign_overlay_tree_sha_gate_fails_closed_against_baked_file(
    tmp_path: Path,
) -> None:
    """ADV-073 / ADV-065: Dockerfile.campaign validates OVERLAY_TREE_SHA256 against baked file, not ENV."""
    baked = tmp_path / "crusher_engine_tree_sha256"
    sha_a = "a" * 64
    sha_b = "b" * 64

    # 1. Mismatch against baked file must fail EVEN IF ENV ENGINE_TREE_SHA256 matches overlay!
    baked.write_text(sha_a + "\n", encoding="ascii")
    mismatch = _run_campaign_gate(baked, overlay_sha=sha_b, env_tree_sha=sha_b)
    assert mismatch.returncode != 0
    assert "overlay tree SHA mismatch" in mismatch.stderr

    # 2. Match against baked file must succeed EVEN IF ENV ENGINE_TREE_SHA256 is unset/unknown!
    matched = _run_campaign_gate(baked, overlay_sha=sha_a, env_tree_sha="unknown")
    assert matched.returncode == 0, matched.stderr

    # 3. Invalid 40-char git SHA-1 in baked file fails closed.
    baked.write_text("a" * 40 + "\n", encoding="ascii")
    short_sha = _run_campaign_gate(baked, overlay_sha="a" * 40)
    assert short_sha.returncode != 0
    assert "invalid digest length" in short_sha.stderr

    # 4. Missing baked file fails closed.
    missing = _run_campaign_gate(tmp_path / "nonexistent_sha", overlay_sha=sha_a)
    assert missing.returncode != 0
    assert "missing or empty" in missing.stderr

    # 5. Missing OVERLAY_TREE_SHA256 fails closed unless ALLOW_UNPINNED_OVERLAY=1.
    unpinned_fail = _run_campaign_gate(baked, overlay_sha="unknown", allow_unpinned="0")
    assert unpinned_fail.returncode != 0
    assert "OVERLAY_TREE_SHA256 is required" in unpinned_fail.stderr

    unpinned_ok = _run_campaign_gate(baked, overlay_sha="unknown", allow_unpinned="1")
    assert unpinned_ok.returncode == 0, unpinned_ok.stderr


def _dockerfile_instructions(dockerfile: Path) -> list[str]:
    """Return logical Dockerfile instructions with line continuations joined."""
    instructions: list[str] = []
    parts: list[str] = []
    for raw in dockerfile.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.endswith("\\"):
            parts.append(line[:-1].rstrip())
            continue
        parts.append(line)
        instructions.append(" ".join(parts))
        parts.clear()
    if parts:
        instructions.append(" ".join(parts))
    return instructions


def _stage_instructions(dockerfile: Path, stage_name: str) -> list[str]:
    """Return instructions belonging to a named build stage."""
    selected: list[str] = []
    in_stage = False
    target = f" as {stage_name.lower()}"
    for instruction in _dockerfile_instructions(dockerfile):
        if instruction.upper().startswith("FROM "):
            in_stage = instruction.lower().endswith(target)
            continue
        if in_stage:
            selected.append(instruction)
    return selected


def _parse_context_copy(instruction: str) -> tuple[list[str], str] | None:
    """Parse build-context COPY sources and destination, ignoring COPY --from=."""
    tokens = instruction.split()
    if not tokens or tokens[0].upper() != "COPY":
        return None
    if any(tok.startswith("--from=") for tok in tokens[1:]):
        return None
    args = [tok for tok in tokens[1:] if not tok.startswith("--")]
    if len(args) < 2:
        return None
    return args[:-1], args[-1]


def _resolve_copy_dest(src: str, dest: str) -> str:
    """Resolve the container-relative path for a copied build-context file."""
    norm_dest = dest.removeprefix("/app/").removeprefix("./")
    if norm_dest in {"", "."}:
        return Path(src).name
    if norm_dest.endswith("/"):
        return f"{norm_dest}{Path(src).name}"
    return norm_dest


def _explicitly_copied_files(dockerfile: Path, stage_name: str) -> dict[str, str]:
    """Map build-context files explicitly COPY'd in ``stage_name`` to target paths."""
    copied: dict[str, str] = {}
    for instruction in _stage_instructions(dockerfile, stage_name):
        parsed = _parse_context_copy(instruction)
        if parsed is None:
            continue
        sources, dest = parsed
        for raw_src in sources:
            src = raw_src.removeprefix("./")
            if not src.endswith("/"):
                copied[src] = _resolve_copy_dest(src, dest)
    return copied


def _extract_test_paths_from_ast(node: ast.AST) -> list[str]:
    """Return all ``tests/*.py`` string literals found inside an AST subtree."""
    found: list[str] = []
    for child in ast.walk(node):
        if not (isinstance(child, ast.Constant) and isinstance(child.value, str)):
            continue
        candidate = child.value.split("::", 1)[0]
        if candidate.startswith("tests/") and candidate.endswith(".py"):
            found.append(candidate)
    return found


def _module_bindings(tree: ast.Module) -> dict[str, ast.AST]:
    """Index top-level variable assignments in ``tree`` by target name."""
    bindings: dict[str, ast.AST] = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign):
            targets = [t.id for t in stmt.targets if isinstance(t, ast.Name)]
            for name in targets:
                bindings[name] = stmt.value
        elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            if stmt.value is not None:
                bindings[stmt.target.id] = stmt.value
    return bindings


def _adv020_runner_pytest_files() -> list[str]:
    """Statically extract every pytest file invoked by ``run_pytest_suite()``."""
    runner_path = REPO_ROOT / "tools" / "reproducibility" / "adv020_cmdstan_verification.py"
    tree = ast.parse(runner_path.read_text(encoding="utf-8"), filename=str(runner_path))
    func = next(
        (
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef) and node.name == "run_pytest_suite"
        ),
        None,
    )
    assert func is not None, "run_pytest_suite() not found in adv020_cmdstan_verification.py"

    targets = set(_extract_test_paths_from_ast(func))
    bindings = _module_bindings(tree)
    referenced = {node.id for node in ast.walk(func) if isinstance(node, ast.Name)}
    for name in referenced & bindings.keys():
        targets.update(_extract_test_paths_from_ast(bindings[name]))
    return sorted(targets)


def test_analysis_dockerfile_copies_adv020_pytest_suite_and_run_summary() -> None:
    """PR #1545 / ADV-020: Dockerfile.analysis must package runner pytest files and raw input."""
    dockerfile = REPO_ROOT / "deploy" / "aws" / "Dockerfile.analysis"
    copied = _explicitly_copied_files(dockerfile, stage_name="analysis")

    pytest_files = _adv020_runner_pytest_files()
    assert pytest_files, "run_pytest_suite() must invoke at least one pytest file"
    assert "tests/test_adv020_verification_runner.py" in pytest_files
    for test_file in pytest_files:
        assert (REPO_ROOT / test_file).is_file(), f"missing runner pytest file: {test_file}"
        assert not _dockerignored(test_file), f".dockerignore excludes runner pytest file: {test_file}"
        assert test_file in copied, (
            f"deploy/aws/Dockerfile.analysis must explicitly COPY {test_file} "
            "(invoked by adv020_cmdstan_verification.py::run_pytest_suite())"
        )
        assert copied[test_file] == test_file, (
            f"deploy/aws/Dockerfile.analysis copies {test_file} to {copied[test_file]!r}, "
            f"expected {test_file!r}"
        )

    raw_input = "docs/norovirus/run_summary.csv"
    assert (REPO_ROOT / raw_input).is_file(), f"missing raw input: {raw_input}"
    assert not _dockerignored(raw_input), f".dockerignore excludes {raw_input}"
    assert raw_input in copied, f"deploy/aws/Dockerfile.analysis must COPY {raw_input}"
    assert copied[raw_input] == raw_input, (
        f"deploy/aws/Dockerfile.analysis copies {raw_input} to {copied[raw_input]!r}, "
        f"expected {raw_input!r}"
    )


def test_analysis_dockerfile_omits_hard_archived_gm_blind_val_01() -> None:
    """ADV-092: Dockerfile.analysis must not package hard-archived gm_blind_val_01."""
    content = (REPO_ROOT / "deploy" / "aws" / "Dockerfile.analysis").read_text(
        encoding="utf-8",
    )
    assert "campaigns/covid/gm_blind_val_01" not in content


def test_campaign_dockerfile_strips_mutable_receipts_before_tree_hash() -> None:
    """ADV-096 / ADV-073: Dockerfile.campaign removes mutable campaign receipts prior to hashing."""
    content = (REPO_ROOT / "deploy" / "aws" / "Dockerfile.campaign").read_text(
        encoding="utf-8",
    )
    rm_idx = content.find("rm -rf /app/campaigns/*/receipts /app/campaigns/*/*/receipts")
    hash_idx = content.find("write_engine_tree_sha256.py /app /etc/crusher_engine_tree_sha256")
    assert rm_idx != -1, "Dockerfile.campaign must strip /app/campaigns/*/receipts"
    assert hash_idx != -1
    assert rm_idx < hash_idx, "receipt stripping must happen before write_engine_tree_sha256.py"
