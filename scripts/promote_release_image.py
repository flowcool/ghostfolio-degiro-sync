"""Promote the highest qualified RC index without changing its bytes."""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from release_image import (highest_candidate_source, release_identity,
                           release_metadata, verify_image_identity)
from release_identity import STABLE_TAG
from verify_release_image import native_manifest_digest

DIGEST = re.compile(r"sha256:[0-9a-f]{64}")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise RuntimeError("Duplicate qualification key")
        result[key] = value
    return result


def output(*args):
    return subprocess.check_output(args, timeout=90, stderr=subprocess.DEVNULL)


def qualification(record, repository, candidate, commit):
    """Release writers attest acceptance; private runner evidence stays private."""
    if (not isinstance(record, dict) or set(record) != {
            "schema", "repository", "rc_tag", "commit", "digest", "native", "labs"}
            or type(record["schema"]) is not int or record["schema"] != 1
            or record["repository"] != repository or record["rc_tag"] != candidate
            or record["commit"] != commit
            or not isinstance(record["digest"], str) or not DIGEST.fullmatch(record["digest"])):
        raise RuntimeError("Qualification identity mismatch")
    native = record["native"]
    if (not isinstance(native, dict) or set(native) != {"amd64", "arm64"}
            or any(not isinstance(d, str) or not DIGEST.fullmatch(d) for d in native.values())
            or len(set(native.values())) != 2):
        raise RuntimeError("Qualification native manifests missing")
    labs = record["labs"]
    # n1/n2 qualify on the empty lab; Golden runs only for major upgrades (Florent 2026-12-17).
    if not isinstance(labs, dict) or "empty" not in labs or not set(labs) <= {"empty", "golden"}:
        raise RuntimeError("Empty lab acceptance is required")
    for lab in labs.values():
        if (not isinstance(lab, dict) or set(lab) != {"status", "cleanup", "evidence_sha256"}
                or lab["status"] != "PASS" or lab["cleanup"] != "stopped"
                or not isinstance(lab["evidence_sha256"], str)
                or not re.fullmatch(r"[0-9a-f]{64}", lab["evidence_sha256"])):
            raise RuntimeError("Successful stopped lab evidence is required")
    return record


def plan():
    if os.environ.get("GITHUB_EVENT_NAME") != "release":
        raise RuntimeError("A release publication event is required")
    tag, prerelease = release_metadata(json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text()))
    repository = os.environ["GITHUB_REPOSITORY"].lower()
    if not re.fullmatch(r"[a-z0-9_.-]+/[a-z0-9_.-]+", repository):
        raise RuntimeError("Invalid repository")
    if prerelease:
        return None
    commit = output("git", "rev-parse", "HEAD").decode().strip()
    version, revision = release_identity(tag, commit)
    subprocess.run(["git", "merge-base", "--is-ancestor", "HEAD", "origin/main"],
                   check=True, timeout=15, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    def resolve(name):
        return output("git", "rev-parse", name + "^{commit}").decode().strip()
    if resolve(tag) != revision:
        raise RuntimeError("Release checkout does not match tag")
    authority = json.loads(output("gh", "api", f"repos/{repository}/releases/tags/{tag}"))
    if (release_metadata({"action": "published", "release": authority}) != (tag, False)
            or not authority.get("published_at")):
        raise RuntimeError("Stable release authority changed")
    tags = output("git", "tag", "--list", tag + "-rc.*").decode().splitlines()
    if not tags:
        # n0 release: no RC, no lab. Allowed only when every change since the previous stable is n0.
        require_n0_only(repository, tag)
        return tag, version, None, None
    candidate = highest_candidate_source(tag, tags, resolve)
    return tag, version, candidate, candidate_qualification(repository, candidate, commit)


def require_n0_only(repository, tag):
    """Fail closed unless every commit since the previous stable belongs to merged PRs labelled only release-tier:n0."""
    def key(name):
        return tuple(int(part) for part in name[1:].split("."))
    stables = [name for name in output("git", "tag", "--list", "v*").decode().splitlines()
               if STABLE_TAG.fullmatch(name) and key(name) < key(tag)]
    if not stables:
        raise RuntimeError("An n0 release needs a previous stable release")
    commits = output("git", "rev-list", max(stables, key=key) + ".." + tag).decode().split()
    if not commits:
        raise RuntimeError("An n0 release needs changes since the previous stable release")
    seen = {}
    for commit in commits:
        pulls = json.loads(output("gh", "api", f"repos/{repository}/commits/{commit}/pulls"))
        if not isinstance(pulls, list) or not pulls:
            raise RuntimeError("An n0 release requires every commit to belong to a pull request")
        for pull in pulls:
            if pull["number"] in seen:
                continue
            tiers = [label["name"] for label in pull.get("labels", [])
                     if label.get("name", "").startswith("release-tier:")]
            if not pull.get("merged_at") or tiers != ["release-tier:n0"]:
                raise RuntimeError(f"PR #{pull['number']} is not a merged release-tier:n0 PR; use an RC")
            seen[pull["number"]] = tiers


def candidate_qualification(repository, candidate, commit):
    release = json.loads(output("gh", "api", f"repos/{repository}/releases/tags/{candidate}"))
    if (release.get("draft") is not False or release.get("prerelease") is not True
            or release.get("tag_name") != candidate or not release.get("published_at")):
        raise RuntimeError("Published RC prerelease required")
    assets = [a for a in release.get("assets", []) if a.get("name") == "lab-qualification.json"]
    if (len(assets) != 1 or type(assets[0].get("id")) is not int
            or assets[0].get("state") != "uploaded" or type(assets[0].get("size")) is not int
            or not 0 < assets[0]["size"] <= 16384):
        raise RuntimeError("One bounded lab-qualification.json asset is required")
    data = output("gh", "api", "-H", "Accept: application/octet-stream",
                  f"repos/{repository}/releases/assets/{assets[0]['id']}")
    if len(data) > 16384:
        raise RuntimeError("Qualification record is too large")
    record = qualification(json.loads(data, object_pairs_hook=unique_object), repository, candidate, commit)
    return record


def inspect(reference):
    return output("docker", "buildx", "imagetools", "inspect", "--raw", reference)


def same_digest(reference, expected):
    raw = inspect(reference)
    if "sha256:" + hashlib.sha256(raw).hexdigest() != expected:
        raise RuntimeError("Index digest mismatch; stop dependent publication")
    return raw


def promote(selected, progress=None, verify_only=False):
    if progress is None:
        progress = {}
    progress["phase"] = "signature verification"
    tag, version, candidate, record = selected
    image = "ghcr.io/" + record["repository"]
    source = image + "@" + record["digest"]
    # Verify before writes. The RC already passed native security/runtime gates.
    subprocess.run(["cosign", "verify", "--certificate-identity",
        f"https://github.com/{record['repository']}/.github/workflows/release-image.yml@refs/tags/{candidate}",
        "--certificate-oidc-issuer", "https://token.actions.githubusercontent.com", source],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    print("Verified candidate workflow signature")
    progress["phase"] = "qualified index verification"
    raw = same_digest(source, record["digest"])
    same_digest(image + ":" + candidate, record["digest"])
    index = json.loads(raw)
    progress["phase"] = "native source identity verification"
    for arch in ("amd64", "arm64"):
        digest = native_manifest_digest(index, arch)
        if digest != record["native"][arch]:
            raise RuntimeError("Native manifest mismatch")
        config = json.loads(output("docker", "buildx", "imagetools", "inspect",
            "--format", "{{json .Image}}", image + "@" + digest))
        verify_image_identity(config, candidate, record["commit"], record["repository"], arch)
    print(f"Verified both native identities: version {version}, commit {record['commit']}")
    if verify_only:
        return raw
    # Re-read release authority, main ancestry, exact tag and version absence.
    progress["phase"] = "release and qualification recheck"
    subprocess.run([sys.executable, "scripts/release_image.py", "--registry"],
                   check=True, timeout=120)
    if plan() != selected:
        raise RuntimeError("Qualification changed during verification")
    progress["phase"] = "version write and readback"
    progress["publication_attempted"] = True
    subprocess.run(["docker", "buildx", "imagetools", "create", "--tag",
                    image + ":" + tag, source], check=True, timeout=120)
    same_digest(image + ":" + tag, record["digest"])
    Path("release-manifest.json").write_bytes(raw)
    Path("release-manifest-digest.txt").write_text(record["digest"])
    progress["phase"] = "current stable release check"
    current = output("gh", "api", f"repos/{record['repository']}/releases/latest", "--jq", ".tag_name").decode().strip()
    if current == tag:
        progress["phase"] = "latest write and readback"
        subprocess.run(["docker", "buildx", "imagetools", "create", "--tag", image + ":latest", source],
                       check=True, timeout=120)
        same_digest(image + ":latest", record["digest"])
        print(f"Verified latest uses the same digest: {record['digest']}")
    else:
        print("Skip latest: publication is not the current stable release")
    print(f"Verified stable uses the same digest as {candidate}: {record['digest']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan", action="store_true", help="Read qualification metadata; no registry writes")
    mode.add_argument("--publish", action="store_true", help="Release workflow only; requires publication authority")
    args = parser.parse_args()
    progress = {"phase": "qualification record", "publication_attempted": False}
    try:
        selected = plan()
        if args.publish:
            if selected is None or selected[2] is None:
                raise RuntimeError("Qualified RC required")
            promote(selected, progress)
        else:
            if selected is not None and selected[2] is not None:
                promote(selected, progress, verify_only=True)
            with open(os.environ["GITHUB_OUTPUT"], "a") as stream:
                stream.write("candidate=" + (selected[2] if selected and selected[2] else "") + "\n")
            print("Qualified RC promotion selected" if selected and selected[2]
                  else "Native stable (n0) build selected" if selected else "Native candidate build selected")
    except Exception:
        if progress["publication_attempted"]:
            outcome = "Publication may be partial; stop, inspect registry evidence and never overwrite the version"
        else:
            outcome = "Promotion refused before publication"
        raise SystemExit(f"{outcome}; failed at {progress['phase']}") from None


if __name__ == "__main__":
    main()
