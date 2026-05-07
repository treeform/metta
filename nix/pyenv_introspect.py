"""Per-distribution metadata for `pyenv.bzl`. Output: JSON to stdout."""

import importlib.metadata as md
import json
import re
import sys
from collections import Counter


def _normalize(name):
    return re.sub(r"[-._]+", "_", name.lower())


def _runtime_deps(dist):
    out = set()
    for raw in dist.requires or []:
        spec, _, marker = raw.partition(";")
        # Skip extras-only and obvious non-Linux deps. Anything else stays
        # in; pyenv.bzl drops references to dists that aren't installed.
        if "extra" in marker and "==" in marker:
            continue
        m = re.search(r"platform_system\s*==\s*['\"]([^'\"]+)['\"]", marker)
        if m and m.group(1).lower() != "linux":
            continue
        spec = re.sub(r"\[[^\]]*\]", "", spec)  # strip extras
        spec = re.split(r"[<>=!~ @]", spec, maxsplit=1)[0].strip()  # strip version
        if spec:
            out.add(_normalize(spec))
    return sorted(out)


def main(site_packages):
    dists = list(md.Distribution.discover(path=[site_packages]))

    # Group files by their top-level path component to figure out which
    # dirs belong to one distribution vs which are shared namespace dirs
    # (google/, opentelemetry/, metta/) hosting multiple distributions.
    # Shared depth-1 dirs need depth-2 globs so each distribution's
    # py_library only globs its own subtree.
    top1_owners = Counter()
    for d in dists:
        seen = set()
        for f in d.files or []:
            s = str(f)
            if s.startswith("../") or "/" not in s:
                continue
            seen.add(s.split("/", 1)[0])
        for x in seen:
            top1_owners[x] += 1

    out = []
    for d in dists:
        dirs, files = set(), set()
        for f in d.files or []:
            s = str(f)
            if s.startswith("../"):  # console scripts in ../bin
                continue
            if "/" not in s:
                files.add(s)
                continue
            parts = s.split("/")
            # Use depth 2 for shared namespaces, depth 1 otherwise.
            depth = 2 if top1_owners[parts[0]] > 1 and len(parts) >= 2 else 1
            dirs.add("/".join(parts[:depth]))
        out.append(
            {
                "name": d.name,
                "normalized": _normalize(d.name),
                "dirs": sorted(dirs),
                "files": sorted(files),
                "deps": _runtime_deps(d),
            }
        )
    print(json.dumps(sorted(out, key=lambda x: x["normalized"]), indent=2))


if __name__ == "__main__":
    main(sys.argv[1])
