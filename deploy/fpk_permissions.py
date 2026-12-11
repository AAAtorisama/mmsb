from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import tarfile
import tempfile
from pathlib import Path

OUTER_REQUIRED = {"manifest", "config/privilege", "config/resource", "app.tgz", "cmd/main"}
PAYLOAD_REQUIRED = {"ui/config", "www/index.html", "server/app/main.py"}


def expected_mode(member: tarfile.TarInfo, *, payload: bool) -> int | None:
    if member.isdir():
        return 0o755
    if not member.isfile():
        return None
    executable = (not payload and member.name.startswith("cmd/")) or (
        payload and member.name.startswith("runtime/bin/")
    )
    return 0o755 if executable else 0o644


def rewrite_tar(data: bytes, *, payload: bool, fix: bool) -> tuple[bytes, list[dict[str, str]]]:
    problems: list[dict[str, str]] = []
    output = io.BytesIO()
    mode = "w:gz" if payload else "w"
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as source, tarfile.open(
        fileobj=output, mode=mode, format=tarfile.PAX_FORMAT
    ) as target:
        for member in source:
            content = source.extractfile(member).read() if member.isfile() else None
            expected = expected_mode(member, payload=payload)
            if expected is not None and member.mode != expected:
                problems.append({
                    "path": ("app.tgz/" if payload else "") + member.name,
                    "actual": oct(member.mode),
                    "expected": oct(expected),
                })
                if fix:
                    member.mode = expected
            target.addfile(member, io.BytesIO(content) if content is not None else None)
    return output.getvalue(), problems


def replace_checksum(manifest: bytes, checksum: str) -> bytes:
    pattern = rb"(?m)^(checksum\s*=\s*)[0-9a-fA-F]+(\r?)$"
    replacement = rb"\g<1>" + checksum.encode("ascii") + rb"\g<2>"
    updated, count = re.subn(pattern, replacement, manifest)
    if count != 1:
        raise ValueError("FPK manifest checksum entry is missing or ambiguous")
    return updated


def inspect_and_normalize(package: Path, fix: bool) -> dict[str, object]:
    outer_bytes = package.read_bytes()
    with tarfile.open(fileobj=io.BytesIO(outer_bytes), mode="r:*") as outer:
        outer_names = set(outer.getnames())
        app_member = outer.getmember("app.tgz")
        app_bytes = outer.extractfile(app_member).read()
        manifest_bytes = outer.extractfile("manifest").read()

    with tarfile.open(fileobj=io.BytesIO(app_bytes), mode="r:*") as payload:
        payload_names = set(payload.getnames())

    normalized_app, payload_mode_problems = rewrite_tar(app_bytes, payload=True, fix=fix)
    checksum = hashlib.md5(normalized_app if fix else app_bytes).hexdigest()
    match = re.search(rb"(?m)^checksum\s*=\s*([0-9a-fA-F]+)\r?$", manifest_bytes)
    checksum_valid = bool(match and match.group(1).decode("ascii").lower() == checksum)
    if fix:
        manifest_bytes = replace_checksum(manifest_bytes, hashlib.md5(normalized_app).hexdigest())

    replacements = {"app.tgz": normalized_app, "manifest": manifest_bytes}
    output = io.BytesIO()
    with tarfile.open(fileobj=io.BytesIO(outer_bytes), mode="r:*") as source, tarfile.open(
        fileobj=output, mode="w", format=tarfile.PAX_FORMAT
    ) as target:
        for member in source:
            content = replacements.get(member.name)
            if content is None and member.isfile():
                content = source.extractfile(member).read()
            if content is not None:
                member.size = len(content)
            target.addfile(member, io.BytesIO(content) if content is not None else None)
    normalized_outer, outer_mode_problems = rewrite_tar(output.getvalue(), payload=False, fix=fix)

    forbidden = sorted(
        name for name in payload_names
        if "/tests/" in name or "__pycache__" in name or ".venv" in name
    )
    mode_problems = outer_mode_problems + payload_mode_problems
    report: dict[str, object] = {
        "outer_entries": len(outer_names),
        "payload_entries": len(payload_names),
        "missing": sorted((OUTER_REQUIRED - outer_names) | (PAYLOAD_REQUIRED - payload_names)),
        "forbidden": forbidden,
        "non_executable": [
            item["path"] for item in mode_problems if item["expected"] == "0o755"
        ],
        "unexpected_modes": mode_problems,
        "checksum_valid": checksum_valid,
    }
    if fix:
        fd, temporary_name = tempfile.mkstemp(prefix=package.name + ".", dir=package.parent)
        os.close(fd)
        temporary = Path(temporary_name)
        try:
            temporary.write_bytes(normalized_outer)
            os.replace(temporary, package)
        finally:
            if temporary.exists():
                temporary.unlink()
    return report


def has_failures(report: dict[str, object]) -> bool:
    return bool(
        report["missing"] or report["forbidden"] or report["unexpected_modes"]
        or not report["checksum_valid"]
    )


def has_structural_failures(report: dict[str, object]) -> bool:
    """设备可安装性检查：只要求结构完整、checksum 有效。

    fnpack 在 Windows 上写出的 0666/0777 权限会被真机接受；改写权限会破坏
    应用中心对包的校验（实测安装返回 10111），因此发布流程只做结构校验。
    """
    return bool(report["missing"] or report["forbidden"] or not report["checksum_valid"])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("package", type=Path)
    parser.add_argument("--fix", action="store_true")
    parser.add_argument("--structure-check", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()

    initial = inspect_and_normalize(args.package, args.fix)
    report = inspect_and_normalize(args.package, False) if args.fix else initial
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    if args.structure_check:
        if has_structural_failures(report):
            print("FPK structure/checksum invalid; package is not installable.")
            return 1
        print(f"FPK structure and checksum: OK ({args.package})")
        return 0
    if has_failures(report):
        if not args.fix:
            print("FPK verification failed; use --fix only for unsigned local packages.")
        return 1
    print(f"FPK content, checksum and executable permissions: OK ({args.package})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
