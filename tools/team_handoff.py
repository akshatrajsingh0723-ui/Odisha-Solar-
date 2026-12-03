"""Zip-based hand-off between the three devices, with file ownership enforced (see docs/TEAM_PLAN.md).

Device A (integrator):
  python tools/team_handoff.py make-base                 # zip of the committed tree + manifest -> dist/odisha-solar-team-base-<id>.zip
  python tools/team_handoff.py apply handoff_B_....zip --dry-run   # check a returned zip without changing anything
  python tools/team_handoff.py apply handoff_B_....zip   # copy the device's files in (then: pytest -q, review, commit)
Devices B and C (inside the unzipped base folder):
  python tools/team_handoff.py check B                   # list my changes; flag any file I do not own
  python tools/team_handoff.py pack B                    # run tests, then zip only my changed files -> handoff_B_<time>.zip

Ownership: tools/team_ownership.json (A owns everything not listed for B or C).
Change detection: SHA-256 of each file against docs/team_base_manifest.json, ignoring CRLF vs LF in text files.
Standard library only.
"""
from __future__ import annotations

import argparse, fnmatch, hashlib, io, json, os, subprocess, sys, tarfile, zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path.cwd()
MANIFEST = "docs/team_base_manifest.json"
OWNERSHIP = "tools/team_ownership.json"
APPLIED = "docs/handoff/applied.json"
SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", "node_modules", "dist", ".claude", ".vscode", ".idea"}
SKIP_FILES = {"CLAUDE.local.md", ".DS_Store", "Thumbs.db", ".env", "secrets.toml"}   # personal or secret, never shared
SKIP_PREFIXES = ("data/raw/", "data/processed/")   # git-ignored downloads and intermediates never travel


def norm_sha(data: bytes) -> str:
    if b"\0" not in data[:8192]:            # text: CRLF and LF count as the same content
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def owner(path: str, own: dict) -> str:
    hits = [d for d in ("B", "C") if any(fnmatch.fnmatchcase(path, pat) for pat in own[d])]
    if len(hits) > 1:
        sys.exit(f"ownership file is ambiguous for {path}: {hits}")
    return hits[0] if hits else "A"


def walk_tree(base_files: dict) -> dict[str, str]:
    """Hash the working tree. Under data/raw/ and data/processed/ only files that are part of the base are looked at."""
    out = {}
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for f in filenames:
            rel = Path(dirpath, f).relative_to(ROOT).as_posix()
            if ((rel.startswith(SKIP_PREFIXES) and rel not in base_files) or f in SKIP_FILES or f.endswith((".pyc", ".log"))
                    or fnmatch.fnmatch(f, "handoff_*.zip") or rel == MANIFEST):
                continue
            out[rel] = norm_sha(Path(dirpath, f).read_bytes())
    return out


def load_json(path: str) -> dict:
    p = ROOT / path
    if not p.exists():
        sys.exit(f"{path} not found: run this from the project root (the folder with app/, src/, tools/).")
    return json.loads(p.read_text(encoding="utf-8"))


def diff(manifest: dict) -> tuple[dict, list]:
    base = manifest["files"]
    tree = walk_tree(base)
    changed = {p: h for p, h in tree.items() if base.get(p) != h}
    deleted = sorted(p for p in base if p not in tree)
    return changed, deleted


def make_base(_args) -> None:
    if subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, check=True).stdout.strip():
        sys.exit("Commit or stash your changes first: the base zip is built from the last commit.")
    head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    tar = tarfile.open(fileobj=io.BytesIO(subprocess.run(["git", "archive", "--format=tar", "HEAD"],
                                                          capture_output=True, check=True).stdout))
    files, blobs = {}, {}
    for m in tar.getmembers():
        if m.isfile() and m.name != MANIFEST:
            blobs[m.name] = tar.extractfile(m).read()
            files[m.name] = norm_sha(blobs[m.name])
    manifest = {"base_id": head, "created": datetime.now().isoformat(timespec="seconds"), "files": files}
    (ROOT / MANIFEST).write_text(json.dumps(manifest, indent=1, sort_keys=True), encoding="utf-8")
    os.makedirs(ROOT / "dist", exist_ok=True)
    out = ROOT / "dist" / f"odisha-solar-team-base-{head}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in blobs.items():
            z.writestr(f"odisha-solar/{name}", data)
        z.writestr(f"odisha-solar/{MANIFEST}", (ROOT / MANIFEST).read_bytes())
    print(f"base {head}: {len(files)} files -> {out} ({out.stat().st_size/1e6:.1f} MB)")
    print(f"Commit {MANIFEST} on device A so later hand-offs can be checked against it.")


def check(args, quiet: bool = False) -> tuple[dict, list, list]:
    manifest, own = load_json(MANIFEST), load_json(OWNERSHIP)
    changed, deleted = diff(manifest)
    bad = sorted(p for p in list(changed) + deleted if owner(p, own) != args.device)
    if not quiet:
        print(f"Device {args.device}, base {manifest['base_id']}: {len(changed)} new/changed, {len(deleted)} deleted")
        for p in sorted(changed):
            print(("  OK   " if p not in bad else "  NOT YOURS ") + p + ("  (new)" if p not in manifest["files"] else ""))
        for p in deleted:
            print(("  OK   deleted " if p not in bad else "  NOT YOURS deleted ") + p)
    if bad:
        print(f"\n{len(bad)} change(s) are outside device {args.device}'s files (owner in brackets):")
        for p in bad:
            print(f"  {p}  [{owner(p, own)}]")
        print("Undo them (copy the file back from the base zip) and write what you need in "
              f"docs/handoff/{args.device}_requests.md instead.")
    return changed, deleted, bad


def pack(args) -> None:
    changed, deleted, bad = check(args)
    if bad:
        sys.exit(1)
    if not changed and not deleted:
        sys.exit("Nothing changed since the base zip.")
    tests = "skipped"
    if not args.no_tests:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT)
        tests = "passed" if r.returncode == 0 else "failed"
        if tests == "failed" and not args.allow_failing_tests:
            sys.exit("Tests failed: fix them, or pack with --allow-failing-tests and say why in --note.")
    manifest = load_json(MANIFEST)
    info = {"device": args.device, "base_id": manifest["base_id"], "created": datetime.now().isoformat(timespec="seconds"),
            "tests": tests, "note": args.note or "", "files": changed, "deleted": deleted}
    out = ROOT / f"handoff_{args.device}_{datetime.now():%Y%m%d-%H%M}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("HANDOFF.json", json.dumps(info, indent=1, sort_keys=True))
        for p in changed:
            z.write(ROOT / p, f"files/{p}")
    print(f"\nPacked {len(changed)} file(s), {len(deleted)} deletion(s), tests {tests} -> {out.name} "
          f"({out.stat().st_size/1e6:.2f} MB). Send this zip to device A.")


def apply(args) -> None:
    manifest, own = load_json(MANIFEST), load_json(OWNERSHIP)
    applied = json.loads((ROOT / APPLIED).read_text(encoding="utf-8")) if (ROOT / APPLIED).exists() else {}
    with zipfile.ZipFile(args.zip) as z:
        info = json.loads(z.read("HANDOFF.json"))
        dev = info["device"]
        print(f"Hand-off from device {dev}, made {info['created']} on base {info['base_id']}, tests {info['tests']}.")
        if info.get("note"):
            print("Note:", info["note"])
        problems = []
        if info["base_id"] != manifest["base_id"]:
            # A zip from an older base carries that base's copies of files A has since fixed or integrated:
            # applying it would silently revert them, so it is refused unless A has checked the diff by hand.
            msg = (f"built on base {info['base_id']}, but this repo is on base {manifest['base_id']}: the device should "
                   f"unzip the newer base, copy its new work in, and pack again")
            if getattr(args, "allow_old_base", False):
                print("WARNING (allowed by --allow-old-base): " + msg)
            else:
                problems.append(msg)
        for p in list(info["files"]) + info["deleted"]:
            if owner(p, own) != dev:
                problems.append(f"not owned by {dev}: {p} (owner {owner(p, own)})")
        for p, h in info["files"].items():
            if norm_sha(z.read(f"files/{p}")) != h:
                problems.append(f"corrupt in zip: {p}")
        for p in list(info["files"]) + info["deleted"]:
            cur = ROOT / p
            cur_h = norm_sha(cur.read_bytes()) if cur.exists() else None
            if cur_h not in {manifest["files"].get(p), applied.get(p), info["files"].get(p)}:
                problems.append(f"changed here since the base (conflict): {p}")
        if problems:
            print("\nREJECTED, nothing was changed:")
            for m in problems:
                print("  " + m)
            sys.exit(1)
        for p in sorted(info["files"]):
            print(("  would write " if args.dry_run else "  write ") + p)
        for p in info["deleted"]:
            print(("  would delete " if args.dry_run else "  delete ") + p)
        if args.dry_run:
            print("Dry run: nothing changed.")
            return
        for p, h in info["files"].items():
            dst = ROOT / p
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(z.read(f"files/{p}"))
            applied[p] = h
        for p in info["deleted"]:
            (ROOT / p).unlink(missing_ok=True)
            applied[p] = None
    (ROOT / APPLIED).parent.mkdir(parents=True, exist_ok=True)
    (ROOT / APPLIED).write_text(json.dumps(applied, indent=1, sort_keys=True), encoding="utf-8")
    print(f"\nApplied. Next: python src/build_app_data.py (if A's data changed), pytest -q, review git diff, "
          f"then commit 'Integrate device {dev} hand-off ({Path(args.zip).name})'.")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("make-base").set_defaults(fn=make_base)
    c = sub.add_parser("check")
    c.add_argument("device", choices=["B", "C"])
    c.set_defaults(fn=lambda a: sys.exit(1 if check(a)[2] else 0))
    pk = sub.add_parser("pack")
    pk.add_argument("device", choices=["B", "C"])
    pk.add_argument("--note", help="short message for device A")
    pk.add_argument("--no-tests", action="store_true")
    pk.add_argument("--allow-failing-tests", action="store_true")
    pk.set_defaults(fn=pack)
    a = sub.add_parser("apply")
    a.add_argument("zip")
    a.add_argument("--dry-run", action="store_true")
    a.add_argument("--allow-old-base", action="store_true",
                   help="apply a zip built on an older base (check git diff afterwards: it may revert A's fixes)")
    a.set_defaults(fn=apply)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
