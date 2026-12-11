"""Repository orchestration. Package format decisions live in sources."""
from __future__ import annotations

import configparser
from contextlib import contextmanager
import datetime
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

import package_update_sources as sources
from package_update_sources import UpdateError, require


def run(repo, argv, env=None, log=None):
    result = subprocess.run(argv, cwd=repo, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if log is not None:
        Path(log).write_text(result.stdout)
    require(result.returncode == 0, f"Command failed ({result.returncode}): {' '.join(map(str, argv))}\n{result.stdout}")
    return result.stdout


def git(repo, *args):
    return run(repo, ["git", *args]).strip()


def repo_root(repo):
    root = Path(repo).resolve()
    require(Path(git(root, "rev-parse", "--show-toplevel")).resolve() == root, "--repo must name the checkout root")
    return root


@contextmanager
def checkout_lock(repo):
    # A Git-local lock is shared across work directories without dirtying the tree.
    path = Path(git(repo, "rev-parse", "--git-path", "package-update.lock"))
    if not path.is_absolute():
        path = repo / path
    with path.open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise UpdateError("Another package update is mutating this checkout") from exc
        yield


def latest_ebuild(repo, name):
    candidates = list((repo / "dev-util" / name).glob(f"{name}-*.ebuild"))
    require(bool(candidates), f"No existing ebuild for {name}")
    return max(candidates, key=lambda p: sources.version_key(p.stem[len(name) + 1:]))


def audit(repo, names):
    """Only reads the checkout and official upstream metadata."""
    repo = repo_root(repo)
    packages = []
    for name in dict.fromkeys(names):
        item = sources.latest(name)
        old = latest_ebuild(repo, name)
        current = old.stem[len(name) + 1:]
        require(sources.version_key(item["version"]) >= sources.version_key(current), f"Upstream version is older than overlay: {name}")
        item.update(current=current, update=item["version"] != current)
        packages.append(item)
    return {"schema": 1, "repo": str(repo), "head": git(repo, "rev-parse", "HEAD"), "packages": packages}


def file_hashes(repo, paths):
    result = {}
    for name in paths:
        p = repo / name
        require(not p.is_symlink(), f"Symlink is not an allowed output: {name}")
        result[name] = sources.hash_file(p) if p.is_file() else None
    return result


def write_state(state):
    path = Path(state["work"]) / "state.json"
    partial = path.with_suffix(".json.new")
    partial.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")
    partial.replace(path)
    return path


def work_directory(repo, work):
    if work is None:
        work = Path(tempfile.mkdtemp(prefix="gentoo-package-update-"))
    else:
        work = Path(work)
        require(work.is_absolute(), "--work-dir must be absolute")
        work.mkdir(parents=True, exist_ok=True)
    work = work.resolve()
    require(not work.is_relative_to(repo) and not repo.is_relative_to(work), "Task directory must be outside and separate from checkout")
    require(not any(work.iterdir()), "Task directory must be empty; retain failed task directories for recovery")
    return work


def check_clean_targets(repo, names):
    paths = ["README.md"]
    for name in names:
        paths.extend([f"dev-util/{name}", f"metadata/md5-cache/dev-util/{name}-*"])
    require(not git(repo, "status", "--porcelain", "--", *paths), "Selected packages, their metadata cache and README must be clean")


def update_readme(text, packages):
    today = datetime.date.today().isoformat()
    for item in packages:
        if not item["update"]:
            continue
        pattern = rf'^\| `dev-util/{re.escape(item["name"])}` \| `{re.escape(item["current"])}` \| \d{{4}}-\d{{2}}-\d{{2}} \|$'
        require(len(re.findall(pattern, text, flags=re.MULTILINE)) == 1, f'Cannot locate unique dated README version row for {item["name"]}')
        new = f'| `dev-util/{item["name"]}` | `{item["version"]}` | {today} |'
        text = re.sub(pattern, lambda match: new, text, flags=re.MULTILINE)
    return text


def prepare(repo, names, work=None):
    repo = repo_root(repo)
    with checkout_lock(repo):
        check_clean_targets(repo, names)
        state = audit(repo, names)
        directory = work_directory(repo, work)
        state.update(work=str(directory), status="preparing", paths=[], baseline={}, checks=[])
        write_state(state)
        try:
            for item in state["packages"]:
                # Even an already-current package is checked against official bytes.
                for asset in item["assets"]:
                    path = sources.download(asset, directory)
                    asset["inspection"] = sources.inspect_asset(item["name"], path, item["version"], asset)
                if item["update"]:
                    name, version = item["name"], item["version"]
                    item["template"] = str(latest_ebuild(repo, name).relative_to(repo))
                    item["ebuild"] = f"dev-util/{name}/{name}-{version}.ebuild"
                    item["cache"] = f"metadata/md5-cache/dev-util/{name}-{version}"
                    state["paths"].extend([item["ebuild"], item["cache"], f"dev-util/{name}/Manifest"])
            changed = [p for p in state["packages"] if p["update"]]
            if changed:
                state["paths"].append("README.md")
            state["paths"] = sorted(set(state["paths"]))
            state["baseline"] = file_hashes(repo, state["paths"])
            readme_text = update_readme((repo / "README.md").read_text(), changed) if changed else None
            check_clean_targets(repo, names)
            require(git(repo, "rev-parse", "HEAD") == state["head"], "HEAD changed during preparation")
            # Persist old bytes before the first repository edit, for manual recovery.
            backup = directory / "originals"
            for path in state["paths"]:
                src = repo / path
                if src.exists():
                    dst = backup / path
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dst)
            for item in changed:
                require(not (repo / item["ebuild"]).exists(), "New ebuild already exists")
                (repo / item["ebuild"]).write_bytes((repo / item["template"]).read_bytes())
            if changed:
                readme = repo / "README.md"
                readme.write_text(readme_text)
            state["status"] = "prepared" if changed else "current"
            state["prepared_hashes"] = file_hashes(repo, state["paths"])
            write_state(state)
            return state
        except BaseException as exc:
            state.update(status="prepare-failed", error=str(exc))
            write_state(state)
            raise


def load_state(state_path):
    path = Path(state_path).resolve()
    state = json.loads(path.read_text())
    require(state.get("schema") == 1 and path == Path(state["work"]) / "state.json", "Invalid/moved task state")
    repo = repo_root(state["repo"])
    require(not path.is_relative_to(repo), "State must be outside checkout")
    expected_head = state.get("commit") if state.get("status") in ("committed", "published") else state["head"]
    require(git(repo, "rev-parse", "HEAD") == expected_head, "HEAD changed since preparation/publication")
    expected = set()
    for item in state["packages"]:
        require(item["name"] in sources.PACKAGES, "Unknown state package")
        sources.version_key(item["version"])
        if item["update"]:
            name, version = item["name"], item["version"]
            require(item["ebuild"] == f"dev-util/{name}/{name}-{version}.ebuild" and item["cache"] == f"metadata/md5-cache/dev-util/{name}-{version}", "Invalid planned package paths")
            expected.update([item["ebuild"], item["cache"], f"dev-util/{name}/Manifest", "README.md"])
    require(set(state["paths"]) == expected, "Invalid allowed output paths")
    return repo, state


def snapshot_cache(repo, backup):
    backup = Path(backup)
    require(not backup.exists(), "Cache backup already exists")
    root = repo / "metadata/md5-cache"
    snapshot = {}
    for src in root.rglob("*"):
        require(not src.is_symlink(), "Unexpected metadata cache symlink")
        if src.is_file():
            name = str(src.relative_to(repo))
            dst = backup / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            snapshot[name] = sources.hash_file(src)
    return snapshot


def restore_cache(repo, backup, snapshot, allowed):
    root = repo / "metadata/md5-cache"
    for path in root.rglob("*"):
        if path.is_file() or path.is_symlink():
            name = str(path.relative_to(repo))
            if name not in snapshot and name not in allowed:
                path.unlink()
    for name, digest in snapshot.items():
        if name in allowed:
            continue
        src, dst = Path(backup) / name, repo / name
        require(sources.hash_file(src) == digest, f"Corrupt recovery backup: {name}")
        if dst.is_symlink():
            dst.unlink()
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)


def repository_configuration(repo, work):
    # portageq exposes merged configuration, preserving profile-specific masters.
    text = run(repo, ["portageq", "repos_config", "/"])
    config = configparser.ConfigParser(interpolation=None, strict=False)
    config.read_string(text)
    require(config.has_section("gentoo") and config.has_section("bit0rez"), "System repository configuration missing gentoo/bit0rez")
    config["bit0rez"]["location"] = str(repo)
    buffer = io.StringIO()
    config.write(buffer)
    text = buffer.getvalue()
    (work / "repositories.conf").write_text(text)
    return text


def check_generated(repo, item):
    ebuild = repo / item["ebuild"]
    cache = repo / item["cache"]
    require(cache.is_file(), f"Missing metadata cache: {cache}")
    require(f"_md5_={sources.hash_file(ebuild, 'md5')}" in cache.read_text().splitlines(), "Metadata _md5_ does not match ebuild")
    rows = {}
    for line in (repo / "dev-util" / item["name"] / "Manifest").read_text().splitlines():
        fields = line.split()
        if fields and fields[0] == "DIST":
            rows[fields[1]] = fields
    for asset in item["assets"]:
        require(asset["filename"] in rows, f'Manifest missing {asset["filename"]}')
        fields = rows[asset["filename"]]
        archive = Path(item["work"]) / asset["filename"]
        require(int(fields[2]) == archive.stat().st_size == asset["size"], "Manifest size mismatch")
        hashes = dict(zip(fields[3::2], fields[4::2]))
        require(bool(hashes), "Manifest has no digests")
        for algorithm, digest in hashes.items():
            require(sources.hash_file(archive, algorithm.lower()) == digest, f"Manifest {algorithm} mismatch")


def check_receipt(repo, state):
    receipt = state.get("receipt")
    require(state.get("status") == "verified" and isinstance(receipt, dict), "A successful verify receipt is required")
    require(receipt.get("head") == git(repo, "rev-parse", "HEAD") == state["head"], "Verification HEAD changed")
    require(receipt.get("hashes") == file_hashes(repo, state["paths"]), "Files changed after verification; run verify again")
    require(receipt.get("checks") == state["checks"] and bool(receipt["checks"]), "Incomplete verification checks")


def supported_profiles(config, arches, checked):
    """Use pkgcheck's installed profile evaluator; never guess libc from a path."""
    repositories = configparser.ConfigParser(interpolation=None, strict=False)
    repositories.read_string(config)
    profiles_root = str(Path(repositories["gentoo"]["location"]) / "profiles")
    # pkgcore is a required dependency of the external pkgcheck tool. Keep its
    # profile evaluation in a subprocess so the updater itself remains stdlib.
    query = '''import json,sys
from pathlib import Path
try:
    from pkgcore.ebuild.profiles import OnDiskProfile
except ImportError as exc:
    raise SystemExit('Prerequisite missing: pkgcore (pkgcheck dependency) must be importable by ' + sys.executable + '; no packages were installed') from exc
root, arches = Path(sys.argv[1]), set(sys.argv[2].split(','))
selected, excluded = [], []
for line in (root / 'profiles.desc').read_text().splitlines():
    fields = line.split('#', 1)[0].split()
    if not fields:
        continue
    if len(fields) != 3:
        raise ValueError('Malformed profiles.desc entry: ' + line)
    arch, path, status = fields
    if arch not in arches or status not in ('stable', 'dev'):
        continue
    libc = OnDiskProfile(str(root), path).default_env.get('ELIBC')
    entry = dict(arch=arch, path=path, status=status, elibc=libc)
    (selected if libc == 'glibc' else excluded).append(entry)
print(json.dumps(dict(selected=selected, excluded=excluded)))
'''
    output = checked("profile-selection-" + "-".join(sorted(arches)), [sys.executable, "-B", "-c", query, profiles_root, ",".join(sorted(arches))])
    selection = json.loads(output)
    require(isinstance(selection.get("selected"), list) and isinstance(selection.get("excluded"), list), "Invalid supported profile discovery")
    for arch in arches:
        require(any(p["arch"] == arch and p["elibc"] == "glibc" for p in selection["selected"]), f"No supported glibc profiles found for {arch}")
    require(all(p["elibc"] == "glibc" and p["arch"] in arches and p["status"] in ("stable", "dev") for p in selection["selected"]), "Invalid supported profile selection")
    selection["scope"] = "stable and dev (pkgcheck default); matching package architectures; effective ELIBC=glibc"
    return selection


def verify(state_path):
    repo, state = load_state(state_path)
    with checkout_lock(repo):
        require(state["status"] in ("prepared", "verify-failed", "verified"), "No prepared update to verify")
        state.pop("receipt", None)
        state.update(status="verifying", checks=[])
        write_state(state)
        work = Path(state["work"])
        logs = work / ("verify-" + datetime.datetime.now().strftime("%Y%m%d%H%M%S%f"))
        logs.mkdir()
        backup = logs / "md5-cache-before"
        try:
            snapshot = snapshot_cache(repo, backup)
        except BaseException as exc:
            state.update(status="verify-failed", error=f"Cache backup failed before checks: {exc}", recovery=str(logs))
            write_state(state)
            raise
        (logs / "md5-cache-snapshot.json").write_text(json.dumps(snapshot, indent=2))
        allowed = {p["cache"] for p in state["packages"] if p["update"] and state["baseline"].get(p["cache"]) is None}
        state["recovery"] = str(logs)
        write_state(state)
        try:
            try:
                config = repository_configuration(repo, work)
            finally:
                restore_cache(repo, backup, snapshot, set())
            env = dict(os.environ, PORTAGE_REPOSITORIES=config, PORTDIR_OVERLAY=str(repo), DISTDIR=str(work), FEATURES=os.environ.get("FEATURES", "") + " -news", XDG_CACHE_HOME=str(work / "cache"), PORTAGE_TMPDIR=str(work / "portage"))
            (work / "portage").mkdir(exist_ok=True)
            (work / "egencache").mkdir(exist_ok=True)
            def checked(label, argv):
                command_backup = logs / f"{len(state['checks']):02d}-{label}-cache"
                command_snapshot = snapshot_cache(repo, command_backup)
                try:
                    output = run(repo, argv, env=env, log=logs / f"{len(state['checks']):02d}-{label}.log")
                finally:
                    # Every external command can invoke Portage indirectly.
                    restore_cache(repo, command_backup, command_snapshot, allowed if argv[0] == "egencache" else set())
                state["checks"].append({"name": label, "command": list(map(str, argv)), "result": "passed", "gate": True, "output": output})
                write_state(state)
                return output
            for item in state["packages"]:
                if not item["update"]:
                    continue
                item["work"] = str(work)
                for asset in item["assets"]:
                    archive = sources.download(asset, work)
                    sources.inspect_asset(item["name"], archive, item["version"], asset)
                checked("bash-" + item["name"], ["bash", "-n", item["ebuild"]])
                checked("manifest-" + item["name"], ["ebuild", item["ebuild"], "manifest"])
                checked("egencache-" + item["name"], ["egencache", "--jobs", "1", "--cache-dir", str(work / "egencache"), "--repositories-configuration", config, "--repo", "bit0rez", "--update", f"dev-util/{item['name']}"])
                check_generated(repo, item)
                if item["name"] == "chatgpt-bin":
                    desktop = work / "chatgpt.desktop"
                    desktop.write_text(item["assets"][0]["inspection"]["desktop"])
                    checked("desktop", ["desktop-file-validate", str(desktop)])
                # First retain all-profile findings as diagnostics, including
                # unsupported libc profiles. Only the supported profile scan is
                # an acceptance gate; its error keywords remain fully enabled.
                common = ["pkgcheck", "scan", "--jobs", "1", "--repo", str(repo)]
                output = checked("pkgcheck-diagnostics-" + item["name"], [*common, "--profiles", "all", f"dev-util/{item['name']}"])
                state["checks"][-1].update(gate=False, result="diagnostic", scope="all profiles; diagnostics, including unsupported libc")
                state.setdefault("warnings", []).append({"package": item["name"], "output": output})
                arches = {asset["arch"] for asset in item["assets"]}
                selection = supported_profiles(config, arches, checked)
                state.setdefault("profile_selection", {})[item["name"]] = selection
                write_state(state)
                profiles = ",".join(sorted(p["path"] for p in selection["selected"]))
                checked("pkgcheck-supported-" + item["name"], [*common, "--arches", ",".join(sorted(arches)), "--profiles", profiles, "--exit", "error", f"dev-util/{item['name']}"])
                checked("emerge-" + item["name"], ["emerge", "--pretend", "--verbose", "--oneshot", f"=dev-util/{item['name']}-{item['version']}::bit0rez"])
                check_generated(repo, item)
            checked("diff", ["git", "diff", "--check"])
            state.update(status="verified", receipt={"head": state["head"], "hashes": file_hashes(repo, state["paths"]), "checks": state["checks"]})
            write_state(state)
            return state
        except BaseException as exc:
            state.update(status="verify-failed", error=str(exc))
            state.pop("receipt", None)
            write_state(state)
            raise
        finally:
            try:
                restore_cache(repo, backup, snapshot, allowed)
            except BaseException as exc:
                state.update(status="verify-failed", error=f"Cache restoration failed; recover from {backup}: {exc}")
                state.pop("receipt", None)
                write_state(state)
                raise


def publish(state_path, message, push=False):
    repo, state = load_state(state_path)
    with checkout_lock(repo):
        require(bool(message.strip()), "Commit message is required")
        require(not git(repo, "diff", "--cached", "--name-only"), "Index must be empty before publication")
        paths = state["paths"]
        already_committed = state["status"] in ("committed", "published")
        if already_committed:
            require(state["receipt"]["hashes"] == file_hashes(repo, paths), "Files changed after commit")
            require(not git(repo, "status", "--porcelain", "--", *paths), "Package files changed after commit")
        else:
            check_receipt(repo, state)
            changed = git(repo, "status", "--porcelain", "--", *paths)
            require(bool(changed), "No package update to publish")
        branch = git(repo, "symbolic-ref", "--quiet", "--short", "HEAD")
        remote_before = None
        if push:
            remote_before = git(repo, "ls-remote", "--heads", "origin", f"refs/heads/{branch}")
            require(bool(remote_before), "Remote branch must already exist")
            remote_before = remote_before.split()[0]
            expected_remote = {state["head"], state["commit"]} if already_committed else {state["head"]}
            require(remote_before in expected_remote, "Remote must equal preparation HEAD (or this task's committed SHA on retry); refusing to publish unrelated history")
        if already_committed:
            commit = state["commit"]
        else:
            commit = commit_update(repo, state, message)
            state.update(status="committed", commit=commit)
            write_state(state)
        validate_commit(repo, state)
        if push:
            # A normal push also rejects a concurrent non-fast-forward update.
            current_remote = git(repo, "ls-remote", "--heads", "origin", f"refs/heads/{branch}").split()[0]
            require(current_remote == remote_before, "Remote moved; commit retained locally without pushing")
            if current_remote != commit:
                git(repo, "push", "origin", f"HEAD:refs/heads/{branch}")
            require(git(repo, "ls-remote", "--heads", "origin", f"refs/heads/{branch}").split()[0] == commit, "Remote SHA mismatch after push")
            state.update(status="published", remote_sha=commit)
            write_state(state)
        state["git_status"] = git(repo, "status", "--short")
        write_state(state)
        return state


def validate_commit(repo, state):
    commit = state["commit"]
    require(git(repo, "rev-parse", f"{commit}^") == state["head"], "Commit parent differs from preparation HEAD; local commit retained")
    changed = set(git(repo, "diff-tree", "--no-commit-id", "--name-only", "-r", commit).splitlines())
    require(bool(changed) and changed <= set(state["paths"]), "Commit contains unexpected paths; local commit retained without push")
    expected = state["receipt"]["hashes"]
    for path in state["paths"]:
        blob = subprocess.run(["git", "show", f"{commit}:{path}"], cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        require(blob.returncode == 0, f"Cannot inspect committed output: {path}")
        require(hashlib.sha256(blob.stdout).hexdigest() == expected[path], f"Committed blob differs from verified content: {path}; local commit retained")
    require(file_hashes(repo, state["paths"]) == expected, "Worktree changed during commit; local commit retained without push")


def commit_update(repo, state, message):
    paths = state["paths"]
    print(run(repo, ["git", "diff", "--", *paths]), end="")
    # git diff omits untracked ebuilds; print their bytes for the review log.
    for path in paths:
        if not git(repo, "ls-files", "--", path) and (repo / path).exists():
            print(f"+++ {path}\n{(repo / path).read_text()}")
    git(repo, "add", "--", *paths)
    staged = set(git(repo, "diff", "--cached", "--name-only").splitlines())
    require(staged <= set(paths) and bool(staged), "Unexpected staged paths")
    git(repo, "diff", "--cached", "--check")
    print(run(repo, ["git", "diff", "--cached", "--", *paths]), end="")
    check_receipt(repo, state)
    git(repo, "commit", "-m", message)
    return git(repo, "rev-parse", "HEAD")
