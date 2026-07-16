#!/usr/bin/env python3
"""Validate and assemble one isolated Context Pack."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

ID_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
COMPONENT_TYPES = {"policy", "domain", "workflow", "artifact"}
STATUSES = {"draft", "candidate", "confirmed", "deprecated", "archived"}
SENSITIVITY = {"public", "personal-private", "internal", "confidential"}
CHANGE_LAYERS = {"document", "project", "artifact", "workflow", "domain", "policy", "evidence"}
AUTHORITIES = {"inferred", "user-confirmed", "formal-source"}


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load_pack(pack: Path) -> dict:
    manifest_path = pack / "manifest.json"
    if not manifest_path.is_file():
        raise ValueError(f"missing manifest: {manifest_path}")
    manifest = read_json(manifest_path)
    if manifest.get("schema_version") != 1:
        raise ValueError("unsupported pack schema_version")
    if manifest.get("space") not in {"work", "creator", "exploration"}:
        raise ValueError("invalid pack space")
    return manifest


def component_index(pack: Path, manifest: dict) -> dict[str, tuple[dict, Path]]:
    result: dict[str, tuple[dict, Path]] = {}
    for relative_root in manifest.get("component_roots", []):
        root = pack / relative_root
        if not root.is_dir():
            raise ValueError(f"missing component root: {root}")
        for metadata_path in sorted(root.glob("*/component.json")):
            metadata = read_json(metadata_path)
            component_id = metadata.get("id", "")
            if component_id in result:
                raise ValueError(f"duplicate component id: {component_id}")
            result[component_id] = (metadata, metadata_path.parent)
    return result


def validate_component(component: dict, root: Path, pack_space: str) -> list[str]:
    errors: list[str] = []
    component_id = component.get("id", "")
    if not ID_PATTERN.fullmatch(component_id):
        errors.append(f"invalid component id: {component_id!r}")
    if component.get("space") != pack_space:
        errors.append(f"space mismatch in {component_id}")
    if component.get("type") not in COMPONENT_TYPES:
        errors.append(f"invalid type in {component_id}")
    if component.get("status") not in STATUSES:
        errors.append(f"invalid status in {component_id}")
    if component.get("sensitivity") not in SENSITIVITY:
        errors.append(f"invalid sensitivity in {component_id}")
    if not component.get("name"):
        errors.append(f"missing name in {component_id}")
    documents = component.get("documents", [])
    if not documents:
        errors.append(f"no documents in {component_id}")
    for relative in documents:
        path = root / relative
        if not path.is_file() or not path.read_text(encoding="utf-8").strip():
            errors.append(f"missing or empty document: {path}")
    return errors


def validate(pack: Path) -> tuple[int, dict, dict[str, tuple[dict, Path]]]:
    errors: list[str] = []
    try:
        manifest = load_pack(pack)
        components = component_index(pack, manifest)
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1, {}, {}
    for component, root in components.values():
        errors.extend(validate_component(component, root, manifest["space"]))
    profile_ids: set[str] = set()
    for profile_path in sorted((pack / "profiles").glob("*.json")):
        try:
            profile = read_json(profile_path)
            profile_id = profile.get("id", "")
            if not ID_PATTERN.fullmatch(profile_id):
                errors.append(f"invalid profile id: {profile_id!r}")
            if profile_id in profile_ids:
                errors.append(f"duplicate profile id: {profile_id}")
            profile_ids.add(profile_id)
            if profile.get("space") != manifest["space"]:
                errors.append(f"profile space mismatch: {profile_id}")
            for component_id in profile.get("components", []):
                if component_id not in components:
                    errors.append(f"unknown component {component_id} in profile {profile_id}")
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"invalid profile {profile_path}: {exc}")
    evidence_path = pack / manifest.get("evidence_registry", "evidence/registry.json")
    try:
        evidence = read_json(evidence_path)
        for item in evidence.get("items", []):
            source_path = Path(item["path"])
            if not source_path.is_absolute():
                source_path = (pack / source_path).resolve()
            if not source_path.is_file():
                if item.get("required", True):
                    errors.append(f"missing evidence source: {source_path}")
                else:
                    print(f"WARNING: optional evidence unavailable: {source_path}", file=sys.stderr)
            elif item.get("sha256"):
                digest = hashlib.sha256(source_path.read_bytes()).hexdigest()
                if digest != item["sha256"]:
                    errors.append(f"evidence hash mismatch: {source_path}")
    except (OSError, KeyError, json.JSONDecodeError) as exc:
        errors.append(f"invalid evidence registry: {exc}")
    for evaluation_path in sorted((pack / "evaluations").glob("*/cases.json")):
        try:
            evaluation = read_json(evaluation_path)
            profile_id = evaluation.get("profile", "")
            if not (pack / "profiles" / f"{profile_id}.json").is_file():
                errors.append(f"unknown evaluation profile {profile_id}: {evaluation_path}")
            for case in evaluation.get("cases", []):
                for component_id in case.get("expected_components", []):
                    if component_id not in components:
                        errors.append(f"unknown expected component {component_id} in {case.get('id')}")
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"invalid evaluation {evaluation_path}: {exc}")
    candidate_root = pack / manifest.get("change_candidates", "change-candidates")
    if not candidate_root.is_dir():
        errors.append(f"missing change candidate directory: {candidate_root}")
    else:
        for candidate_path in sorted(candidate_root.glob("*.json")):
            if candidate_path.name.endswith(".schema.json"):
                continue
            try:
                candidate = read_json(candidate_path)
                required = {"id", "space", "summary", "source", "proposed_layer", "rationale", "authority", "status", "decision", "created_at"}
                missing = sorted(required - set(candidate))
                if missing:
                    errors.append(f"missing candidate fields {missing}: {candidate_path}")
                if candidate.get("space") != manifest["space"]:
                    errors.append(f"candidate space mismatch: {candidate_path}")
                if candidate.get("proposed_layer") not in CHANGE_LAYERS:
                    errors.append(f"invalid candidate layer: {candidate_path}")
                if candidate.get("authority") not in AUTHORITIES:
                    errors.append(f"invalid candidate authority: {candidate_path}")
            except (OSError, json.JSONDecodeError) as exc:
                errors.append(f"invalid change candidate {candidate_path}: {exc}")
    for error in errors:
        print(f"ERROR: {error}", file=sys.stderr)
    if not errors:
        print(f"validated {manifest['id']}: {len(components)} components, {len(profile_ids)} profiles")
    return (1 if errors else 0), manifest, components


def load_profile(pack: Path, profile_id: str) -> dict:
    path = pack / "profiles" / f"{profile_id}.json"
    if not path.is_file():
        raise ValueError(f"unknown profile: {profile_id}")
    return read_json(path)


def assemble(pack: Path, profile_id: str, project: str | None, output: Path | None) -> Path:
    code, manifest, components = validate(pack)
    if code:
        raise ValueError("pack validation failed")
    profile = load_profile(pack, profile_id)
    parts = [
        f"# Context Packet: {profile['name']}",
        f"- Space: `{manifest['space']}`\n- Pack: `{manifest['id']}`\n- Classification: `{manifest['classification']}`",
    ]
    for component_id in profile["components"]:
        metadata, root = components[component_id]
        parts.append(
            f"# Component: {metadata['name']}\n\n"
            f"- ID: `{component_id}`\n- Type: `{metadata['type']}`\n"
            f"- Status: `{metadata['status']}`\n- Sensitivity: `{metadata['sensitivity']}`"
        )
        for relative in metadata["documents"]:
            parts.append((root / relative).read_text(encoding="utf-8").strip())
    if project:
        project_root = pack / "projects" / project
        if not project_root.is_dir():
            raise ValueError(f"unknown project: {project}")
        for name in ("confirmed-context.md", "overrides.md", "open-questions.md"):
            path = project_root / name
            if path.is_file() and path.read_text(encoding="utf-8").strip():
                parts.append(path.read_text(encoding="utf-8").strip())
    result = "\n\n".join(parts).strip() + "\n"
    destination = output or pack / "build" / profile_id / "CONTEXT.md"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(result, encoding="utf-8")
    print(f"assembled: {destination}")
    return destination


def inspect_pack(pack: Path) -> int:
    code, manifest, components = validate(pack)
    if code:
        return code
    print(f"space={manifest['space']} classification={manifest['classification']}")
    for component_id, (metadata, _) in components.items():
        print(f"{component_id}\t{metadata['type']}\t{metadata['status']}\t{metadata['name']}")
    return 0


def evaluate(pack: Path, suite: str) -> int:
    code, manifest, _ = validate(pack)
    if code:
        return code
    path = pack / "evaluations" / suite / "cases.json"
    if not path.is_file():
        raise ValueError(f"unknown evaluation suite: {suite}")
    evaluation = read_json(path)
    profile = load_profile(pack, evaluation["profile"])
    failures = 0
    for case in evaluation.get("cases", []):
        case_id = case["id"]
        if case.get("expected_components"):
            expected = case["expected_components"]
            actual = profile.get("components", [])
            if expected == actual:
                print(f"PASS {case_id}: component selection")
            else:
                print(f"FAIL {case_id}: expected {expected}, got {actual}")
                failures += 1
        elif case.get("expected_route"):
            route = case["expected_route"]
            if route != manifest["space"] and manifest.get("cross_space_export") == "deny_by_default":
                print(f"PASS {case_id}: route isolated from {manifest['space']}")
            else:
                print(f"FAIL {case_id}: cross-space isolation not established")
                failures += 1
        else:
            print(f"REVIEW {case_id}: behavioral assertions require an AI execution")
    return 1 if failures else 0


def capture_change(
    pack: Path,
    summary: str,
    source: str,
    proposed_layer: str,
    rationale: str,
    authority: str,
    project: str | None,
) -> Path:
    manifest = load_pack(pack)
    if proposed_layer not in CHANGE_LAYERS:
        raise ValueError(f"invalid proposed layer: {proposed_layer}")
    if authority not in AUTHORITIES:
        raise ValueError(f"invalid authority: {authority}")
    if proposed_layer == "document":
        decision = "no-promotion"
    elif proposed_layer == "project":
        decision = "project-review"
    else:
        decision = "candidate-review"
    now = datetime.now().astimezone()
    timestamp = now.strftime("%Y%m%d-%H%M%S")
    slug = re.sub(r"[^a-z0-9]+", "-", summary.lower()).strip("-")[:40] or "change"
    candidate_id = f"{timestamp}-{slug}"
    record = {
        "id": candidate_id,
        "space": manifest["space"],
        "summary": summary,
        "source": source,
        "project": project,
        "proposed_layer": proposed_layer,
        "rationale": rationale,
        "authority": authority,
        "status": "candidate",
        "decision": decision,
        "created_at": now.isoformat(timespec="seconds"),
    }
    root = pack / manifest.get("change_candidates", "change-candidates")
    root.mkdir(parents=True, exist_ok=True)
    destination = root / f"{candidate_id}.json"
    destination.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"captured: {destination}")
    print(f"decision={decision}; confirmed components were not modified")
    return destination


def review_queue(pack: Path) -> int:
    manifest = load_pack(pack)
    root = pack / manifest.get("change_candidates", "change-candidates")
    count = 0
    for path in sorted(root.glob("*.json")):
        if path.name.endswith(".schema.json"):
            continue
        item = read_json(path)
        print(f"{item['id']}\t{item['status']}\t{item['proposed_layer']}\t{item['decision']}\t{item['summary']}")
        count += 1
    print(f"queue items: {count}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("validate", "inspect"):
        item = sub.add_parser(command)
        item.add_argument("--pack", type=Path, required=True)
    assemble_parser = sub.add_parser("assemble")
    assemble_parser.add_argument("--pack", type=Path, required=True)
    assemble_parser.add_argument("--profile", required=True)
    assemble_parser.add_argument("--project")
    assemble_parser.add_argument("--output", type=Path)
    evaluate_parser = sub.add_parser("evaluate")
    evaluate_parser.add_argument("--pack", type=Path, required=True)
    evaluate_parser.add_argument("--suite", required=True)
    capture_parser = sub.add_parser("capture-change")
    capture_parser.add_argument("--pack", type=Path, required=True)
    capture_parser.add_argument("--summary", required=True)
    capture_parser.add_argument("--source", required=True)
    capture_parser.add_argument("--layer", choices=sorted(CHANGE_LAYERS), required=True)
    capture_parser.add_argument("--rationale", required=True)
    capture_parser.add_argument("--authority", choices=sorted(AUTHORITIES), default="inferred")
    capture_parser.add_argument("--project")
    queue_parser = sub.add_parser("review-queue")
    queue_parser.add_argument("--pack", type=Path, required=True)
    args = parser.parse_args()
    pack = args.pack.resolve()
    try:
        if args.command == "validate":
            return validate(pack)[0]
        if args.command == "inspect":
            return inspect_pack(pack)
        if args.command == "assemble":
            assemble(pack, args.profile, args.project, args.output)
            return 0
        if args.command == "evaluate":
            return evaluate(pack, args.suite)
        if args.command == "capture-change":
            capture_change(pack, args.summary, args.source, args.layer, args.rationale, args.authority, args.project)
            return 0
        if args.command == "review-queue":
            return review_queue(pack)
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
