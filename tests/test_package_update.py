"""Offline acceptance checks; no downloads, installs, or system Portage calls."""

import copy
import hashlib
import importlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
import datetime
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
SCRATCH = ROOT / ".cache/package-update-tests"


def tree_bytes(root):
    """Include untracked files, which Git diff alone cannot protect."""
    return {str(p.relative_to(root)): p.read_bytes()
            for p in root.rglob("*") if p.is_file() and ".git" not in p.parts}


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content if isinstance(content, bytes) else content.encode())


def command(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()


def tar_bytes(files):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w:gz") as archive:
        for name, value in files.items():
            data, mode = value if isinstance(value, tuple) else (value, 0o644)
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(data), mode
            archive.addfile(info, io.BytesIO(data))
    return stream.getvalue()


def elf(machine=62):
    return b"\x7fELF\x02\x01" + bytes(12) + machine.to_bytes(2, "little")


def codex_files(version="0.999.0", target="x86_64-unknown-linux-musl"):
    voice = b"voice runtime bytes"
    runtime = json.dumps(dict(schemaVersion=1, target=target.replace("musl", "gnu"),
        libraries=[dict(path="lib/runtime.so", sha256=hashlib.sha256(voice).hexdigest())])).encode()
    return {
        "codex-package.json": json.dumps(dict(version=version, target=target,
            layoutVersion=1, entrypoint="bin/codex", execServer="bin/codex-exec-server",
            resourcesDir="codex-resources", pathDir="codex-path", variant="codex")).encode(),
        "bin/codex": (elf(62 if target.startswith("x86_64") else 183), 0o755),
        "bin/codex-code-mode-host": (elf(62 if target.startswith("x86_64") else 183), 0o755),
        "bin/codex-exec-server": (elf(62 if target.startswith("x86_64") else 183), 0o755),
        "codex-path/helper": b"helper",
        "codex-resources/voice/lib/runtime.so": voice,
        "codex-resources/voice/runtime.json": runtime,
        "codex-resources/voice/manifest.json": json.dumps(dict(
            schemaVersion=1, appVersion=version, appTarget=target,
            voiceTarget=target.replace("musl", "gnu"),
            sha256={"codex-resources/voice/lib/runtime.so": hashlib.sha256(voice).hexdigest(),
                    "codex-resources/voice/runtime.json": hashlib.sha256(runtime).hexdigest()}
        )).encode(),
    }


def deb_bytes(version="26.9999.1", data_overrides=None, control_overrides=None):
    control = dict(Package="chatgpt", Version=version, Architecture="amd64")
    control.update(control_overrides or {})
    files = {
        "usr/lib/chatgpt/ChatGPT": (elf(), 0o755),
        "usr/lib/chatgpt/codex-launcher": (b'#!/bin/sh\nexec "$(dirname "$(readlink -f "$0")")/ChatGPT" "$@"\n', 0o755),
        # This is deliberately unrelated to the application version.
        "usr/lib/chatgpt/version": b"142.0.7444.175",
        "usr/share/applications/chatgpt.desktop": b"[Desktop Entry]\nType=Application\nName=ChatGPT\nExec=chatgpt\n",
        "usr/share/pixmaps/chatgpt.png": b"png",
        "etc/apparmor.d/chatgpt": b"profile",
        "usr/share/doc/chatgpt/copyright": b"copyright",
    }
    for key, value in (data_overrides or {}).items():
        if value is None:
            files.pop(key, None)
        else:
            files[key] = value
    result = b"!<arch>\n"
    for name, data in (("debian-binary", b"2.0\n"),
                       ("control.tar.gz", tar_bytes({"control": "".join(f"{k}: {v}\n" for k, v in control.items()).encode()})),
                       ("data.tar.gz", tar_bytes(files))):
        result += f"{name + '/':<16}{0:<12}{0:<6}{0:<6}{'100644':<8}{len(data):<10}`\n".encode() + data
        if len(data) % 2:
            result += b"\n"
    return result


class FixtureCase(unittest.TestCase):
    def setUp(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(prefix="case-", dir=SCRATCH)
        self.addCleanup(self.tmp.cleanup)
        self.task = Path(self.tmp.name)
        self.repo = self.task / "repo"
        self.repo.mkdir()
        for package, version in (("codex-bin", "0.175.0"),
                                 ("chatgpt-bin", "26.1204.51411")):
            directory = Path("dev-util") / package
            for name in (f"{package}-{version}.ebuild", "Manifest", "metadata.xml"):
                write(self.repo / directory / name, (ROOT / directory / name).read_bytes())
            cache = Path("metadata/md5-cache/dev-util") / f"{package}-{version}"
            write(self.repo / cache, (ROOT / cache).read_bytes())
        # Pin the fixture's table to its ebuilds; the real checkout may already
        # contain a prepared update and its next release must not break tests.
        write(self.repo / "README.md", """# Fixture overlay

## Актуальные версии в overlay

| Пакет | Версия | Проверено |
| --- | --- | --- |
| `dev-util/chatgpt-bin` | `26.1204.51411` | 2026-12-10 |
| `dev-util/codex-bin` | `0.175.0` | 2026-12-10 |
| `dev-util/codex` | `0.174.0` | 2026-12-07 |
""")
        write(self.repo / "metadata/layout.conf", "masters = gentoo\nthin-manifests = true\n")
        write(self.repo / "profiles/repo_name", "bit0rez\n")
        write(self.repo / "dev-util/codex/Manifest", "tracked source manifest\n")
        command(self.repo, "init", "-q", "--template=")
        command(self.repo, "config", "core.hooksPath", "/dev/null")
        command(self.repo, "config", "user.name", "Offline Test")
        command(self.repo, "config", "user.email", "offline@example.invalid")
        paths = list(tree_bytes(self.repo))
        command(self.repo, "add", "--", *paths)
        command(self.repo, "commit", "-qm", "fixture baseline")
        # Reproduce the user's unrelated source-package work, including untracked cache.
        write(self.repo / "dev-util/codex/Manifest", "user source manifest edits\n")
        write(self.repo / "dev-util/codex/codex-0.171.0.ebuild", "user source ebuild\n")
        write(self.repo / "metadata/md5-cache/dev-util/codex-0.171.0", b"user source cache\x00\n")
        self.work = self.task / "work"
        self.work.mkdir()


class SourceContractTests(FixtureCase):
    def setUp(self):
        super().setUp()
        self.sources = importlib.import_module("package_update_sources")

    def test_codex_structure_architecture_permissions_and_voice_checksums(self):
        for target in ("x86_64-unknown-linux-musl", "aarch64-unknown-linux-musl"):
            with self.subTest(valid_target=target):
                path = self.work / "codex.tar.gz"
                path.write_bytes(tar_bytes(codex_files(target=target)))
                self.sources.inspect_codex(path, "0.999.0", target)
        cases = {
            "wrong_arch": {"bin/codex": (elf(183), 0o755)},
            "not_executable": {"bin/codex": (elf(), 0o644)},
            "missing_host": {"bin/codex-code-mode-host": None},
            "wrong_version": {"codex-package.json": b'{"version":"0.1.0","target":"x86_64-unknown-linux-musl"}'},
            "bad_internal_checksum": {"codex-resources/voice/lib/runtime.so": b"corrupt"},
            "missing_voice_runtime": {"codex-resources/voice/runtime.json": None},
            "unsafe_path": {"../outside": b"bad"},
            "unexpected_root": {"codex-package.json": None},
        }
        for name, changes in cases.items():
            with self.subTest(name=name):
                files = codex_files()
                for key, value in changes.items():
                    if value is None:
                        files.pop(key)
                    else:
                        files[key] = value
                path = self.work / "bad.tar.gz"
                path.write_bytes(tar_bytes(files))
                with self.assertRaises(self.sources.UpdateError):
                    self.sources.inspect_codex(path, "0.999.0", "x86_64-unknown-linux-musl")

    def test_chatgpt_uses_control_version_and_capitalized_executable(self):
        path = self.work / "chatgpt.deb"
        path.write_bytes(deb_bytes())
        self.sources.inspect_chatgpt(path, "26.9999.1")
        for name, changes, control in (
            ("wrong_app_version", {}, {"Version": "26.1.1"}),
            ("wrong_arch", {}, {"Architecture": "arm64"}),
            ("missing_capitalized_executable", {"usr/lib/chatgpt/ChatGPT": None, "usr/lib/chatgpt/chatgpt": (elf(), 0o755)}, {}),
            ("missing_launcher", {"usr/lib/chatgpt/codex-launcher": None}, {}),
            ("nonexecutable", {"usr/lib/chatgpt/ChatGPT": (elf(), 0o644)}, {}),
            ("escaping_data", {"../../outside": b"bad"}, {}),
        ):
            with self.subTest(name=name):
                path.write_bytes(deb_bytes(data_overrides=changes, control_overrides=control))
                with self.assertRaises(self.sources.UpdateError):
                    self.sources.inspect_chatgpt(path, "26.9999.1")

    def test_download_rechecks_cached_size_and_hash_without_network(self):
        path = self.work / "archive"
        payload = b"official bytes"
        asset = dict(filename=path.name, url="https://example.invalid/archive", size=len(payload), sha256=hashlib.sha256(payload).hexdigest())
        for content in (b"short", b"x" * len(payload)):
            with self.subTest(content=content), mock.patch.object(self.sources.urllib.request, "urlopen", side_effect=AssertionError("network")):
                path.write_bytes(content)
                with self.assertRaises(self.sources.UpdateError):
                    self.sources.download(asset, self.work)
        path.write_bytes(payload)
        self.assertEqual(self.sources.download(asset, self.work), path)

    def test_official_chatgpt_index_selects_numeric_latest_amd64(self):
        index = "\n\n".join(
            f"Package: chatgpt\nVersion: {v}\nArchitecture: {arch}\n"
            f"Filename: pool/main/c/chatgpt/chatgpt_{v}_amd64.deb\n"
            f"Size: 123\nSHA256: {'a' * 64}\n"
            for v, arch in (("26.9.9", "amd64"), ("26.10.1", "amd64"), ("99.1.1", "arm64")))
        with mock.patch.object(self.sources, "fetch_bytes", return_value=index.encode()):
            release = self.sources.latest("chatgpt-bin")
        self.assertEqual(release["version"], "26.10.1")
        self.assertEqual(release["assets"][0]["url"], self.sources.APT_ROOT + "pool/main/c/chatgpt/chatgpt_26.10.1_amd64.deb")

    def test_codex_official_metadata_requires_both_arches_and_digest(self):
        release = dict(tag_name="rust-v0.999.0", prerelease=False, draft=False, assets=[])
        for target in ("x86_64-unknown-linux-musl", "aarch64-unknown-linux-musl"):
            filename = f"codex-package-{target}.tar.gz"
            release["assets"].append(dict(name=filename, size=123, digest="sha256:" + "a" * 64,
                browser_download_url=f"https://github.com/openai/codex/releases/download/rust-v0.999.0/{filename}"))
        with mock.patch.object(self.sources, "fetch_bytes", return_value=json.dumps(release).encode()):
            self.assertEqual([a["arch"] for a in self.sources.latest("codex-bin")["assets"]], ["amd64", "arm64"])
        for name in ("missing_arch", "missing_hash", "prerelease", "foreign_url"):
            broken = copy.deepcopy(release)
            if name == "missing_arch":
                broken["assets"].pop()
            elif name == "missing_hash":
                broken["assets"][0].pop("digest")
            elif name == "prerelease":
                broken["prerelease"] = True
            else:
                broken["assets"][0]["browser_download_url"] = "https://example.invalid/package"
            with self.subTest(name=name), mock.patch.object(self.sources, "fetch_bytes", return_value=json.dumps(broken).encode()):
                with self.assertRaises(self.sources.UpdateError):
                    self.sources.latest("codex-bin")


class WorkflowTests(FixtureCase):
    def setUp(self):
        super().setUp()
        self.workflow = importlib.import_module("package_update_workflow")
        self.sources = importlib.import_module("package_update_sources")
        self.real_run = self.workflow.run
        self.upstream = {}
        self.archives = {}
        for name, version in (("codex-bin", "0.999.0"), ("chatgpt-bin", "26.9999.1")):
            assets = []
            for arch, target in (("amd64", "x86_64-unknown-linux-musl"), ("arm64", "aarch64-unknown-linux-musl")) if name == "codex-bin" else (("amd64", None),):
                payload = tar_bytes(codex_files(version, target)) if target else deb_bytes(version)
                filename = f"{name}-{version}-{arch}.tar.gz" if target else f"chatgpt-{version}.deb"
                self.archives[filename] = payload
                assets.append(dict(filename=filename, url="https://example.invalid/" + filename,
                                   size=len(payload), sha256=hashlib.sha256(payload).hexdigest(),
                                   arch=arch, **({"target": target} if target else {})))
            self.upstream[name] = dict(name=name, version=version, assets=assets)
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(self.sources, "latest", side_effect=lambda name: copy.deepcopy(self.upstream[name])).start()
        real_download = self.sources.download

        def download(asset, work):
            path = Path(work) / asset["filename"]
            if not path.exists():
                path.write_bytes(self.archives[asset["filename"]])
            return real_download(asset, work)

        mock.patch.object(self.sources, "download", side_effect=download).start()
        self.events = []
        self.failure = None
        self.corrupt_generated_cache = False
        self.old_cache = {p: data for p, data in tree_bytes(self.repo).items() if p.startswith("metadata/md5-cache/")}

    def prepared(self, names=None):
        self.state = self.workflow.prepare(self.repo, names or ["codex-bin", "chatgpt-bin"], self.work)
        self.state_path = self.work / "state.json"
        return self.state

    def fake_tools(self, repo, argv, env=None, log=None):
        tool = str(argv[0])
        if tool == "git":
            return self.real_run(repo, argv, env, log)
        self.events.append(list(map(str, argv)))
        # Check recovery before the next tool, not just once after verify returns.
        for path, data in self.old_cache.items():
            self.assertEqual((self.repo / path).read_bytes(), data, f"cache leaked into {tool}: {path}")
        if tool == sys.executable:
            self.assertEqual(argv[-2], "/system/gentoo/profiles")
            arches = argv[-1].split(",")
            return json.dumps(dict(
                selected=[dict(arch=arch, path=f"default/linux/{arch}/23.0", status="stable", elibc="glibc") for arch in arches],
                excluded=[dict(arch=arch, path=f"default/linux/{arch}/23.0/musl", status="dev", elibc="musl") for arch in arches]))
        if tool == "portageq":
            for path in self.old_cache:
                write(self.repo / path, b"portageq mutated original cache")
            return "[DEFAULT]\nmain-repo = gentoo\n[gentoo]\nlocation = /system/gentoo\n[profile-overlay]\nlocation = /system/profile-overlay\n[bit0rez]\nlocation = /WRONG/COPY\n"
        if tool in ("ebuild", "egencache", "pkgcheck", "emerge"):
            self.assertEqual(env["PORTDIR_OVERLAY"], str(self.repo))
            self.assertIn(f"location = {self.repo}", env["PORTAGE_REPOSITORIES"])
            self.assertIn("/system/profile-overlay", env["PORTAGE_REPOSITORIES"])
            if tool == "pkgcheck":
                self.assertEqual(argv[argv.index("--repo") + 1], str(self.repo))
            if tool == "emerge":
                self.assertIn(argv[-1], [f'=dev-util/{item["name"]}-{item["version"]}::bit0rez' for item in self.state["packages"]])
            # Real Portage can rewrite old/untracked caches and create unsolicited ones.
            for path in self.old_cache:
                write(self.repo / path, b"portage overwrote original bytes")
            write(self.repo / "metadata/md5-cache/unrelated/new-1", b"unsolicited")
        if tool == "ebuild":
            name = Path(argv[1]).parent.name
            manifest = self.repo / "dev-util" / name / "Manifest"
            content = manifest.read_text()
            for asset in self.state["packages"]:
                if asset["name"] == name:
                    for archive in asset["assets"]:
                        payload = self.archives[archive["filename"]]
                        content += f"DIST {archive['filename']} {len(payload)} SHA512 {hashlib.sha512(payload).hexdigest()}\n"
            manifest.write_text(content)
        if tool == "egencache":
            name = argv[-1].split("/")[-1]
            for item in self.state["packages"]:
                if item["name"] == name:
                    digest = hashlib.md5((self.repo / item["ebuild"]).read_bytes()).hexdigest()
                    write(self.repo / item["cache"], f"_md5_={digest}\n")
        if tool == "emerge" and self.corrupt_generated_cache:
            for item in self.state["packages"]:
                if item["update"] and (self.repo / item["cache"]).exists():
                    write(self.repo / item["cache"], b"bad generated cache\n")
        if self.failure and tool == self.failure[0]:
            raise self.failure[1]
        if log:
            Path(log).write_text("fake successful tool\n")
        return ""

    def verify_prepared(self):
        with mock.patch.object(self.workflow, "run", side_effect=self.fake_tools):
            return self.workflow.verify(self.state_path)

    def profile_runner(self, fail_supported=False):
        diagnostic = "NonsolvableDepsInStable: amd64 default/linux/amd64/23.0/musl: elibc_glibc required\n"

        def run(repo, argv, env=None, log=None):
            output = self.fake_tools(repo, argv, env, log)
            if argv[0] == "pkgcheck":
                supported = "--exit" in argv
                output = "" if supported else diagnostic
                if supported and fail_supported:
                    output = "NonsolvableDepsInStable: supported glibc profile: missing runtime dependency\n"
                if log:
                    Path(log).write_text(output)
                if supported and fail_supported:
                    raise self.sources.UpdateError(output)
            return output

        return diagnostic, run

    def test_pkgcheck_retains_musl_diagnostics_and_requires_supported_profile_gate(self):
        self.prepared()
        diagnostic, runner = self.profile_runner()
        with mock.patch.object(self.workflow, "run", side_effect=runner):
            result = self.workflow.verify(self.state_path)
        self.assertEqual(result["status"], "verified")
        self.assertTrue(any(diagnostic in check["output"] for check in result["checks"]))
        diagnostic_checks = [check for check in result["checks"] if check["name"].startswith("pkgcheck-diagnostics-")]
        self.assertTrue(all(check["gate"] is False and check["result"] == "diagnostic" for check in diagnostic_checks))
        self.assertTrue(all(check["command"][check["command"].index("--profiles") + 1] == "all"
                            for check in diagnostic_checks))
        self.assertTrue(all(check["gate"] is True for check in result["checks"]
                            if check["name"].startswith("pkgcheck-supported-")))
        scans = [argv for argv in self.events if argv[0] == "pkgcheck"]
        for item in self.state["packages"]:
            package = "dev-util/" + item["name"]
            diagnostics = [argv for argv in scans if argv[-1] == package and "--exit" not in argv]
            gates = [argv for argv in scans if argv[-1] == package and "--exit" in argv]
            self.assertTrue(diagnostics, f"No full diagnostic scan for {package}")
            self.assertTrue(gates, f"No supported-profile error gate for {package}")
            profiles = []
            for argv in gates:
                self.assertEqual(argv[argv.index("--repo") + 1], str(self.repo))
                self.assertEqual(argv[argv.index("--exit") + 1], "error")
                self.assertNotIn("--keywords", argv)
                self.assertNotIn("--checks", argv)
                selected = argv[argv.index("--profiles") + 1].split(",")
                self.assertTrue(all(p and not p.startswith("-")
                                    and p not in ("stable", "all", "dev", "exp") for p in selected))
                profiles.extend(selected)
                self.assertEqual(set(argv[argv.index("--arches") + 1].split(",")),
                                 {asset["arch"] for asset in item["assets"]})
            selection = result["profile_selection"][item["name"]]
            self.assertEqual(set(profiles), {profile["path"] for profile in selection["selected"]})
            self.assertTrue(all(profile["elibc"] == "glibc" for profile in selection["selected"]))
            self.assertTrue(all(profile["path"] not in profiles for profile in selection["excluded"]))
            for arch in {asset["arch"] for asset in item["assets"]}:
                self.assertTrue(any(f"/{arch}/" in profile for profile in profiles),
                                f"Missing explicit supported {arch} profile for {package}: {profiles}")

    def test_supported_profile_dependency_error_blocks_receipt_and_publication(self):
        self.prepared()
        diagnostic, runner = self.profile_runner(fail_supported=True)
        with mock.patch.object(self.workflow, "run", side_effect=runner), self.assertRaises(self.sources.UpdateError):
            self.workflow.verify(self.state_path)
        result = json.loads(self.state_path.read_text())
        self.assertEqual(result["status"], "verify-failed")
        self.assertNotIn("receipt", result)
        self.assertTrue(any(diagnostic in check["output"] for check in result["checks"]))
        self.assertIn("supported glibc profile", result["error"])
        self.assertTrue(any("supported glibc profile" in path.read_text()
                            for path in self.work.rglob("*.log")))
        with self.assertRaises(self.sources.UpdateError):
            self.workflow.publish(self.state_path, "must fail")

    def test_profile_discovery_uses_effective_libc_and_package_architectures(self):
        gentoo = self.task / "gentoo"
        profiles = gentoo / "profiles"
        cases = (("amd64", "named-musl-but-glibc", "stable", "glibc"),
                 ("arm64", "arm-glibc", "dev", "glibc"),
                 ("amd64", "innocent-name", "dev", "musl"),
                 ("amd64", "experimental", "exp", "glibc"),
                 ("ppc64", "other-architecture", "stable", "glibc"))
        write(profiles / "profiles.desc", "".join(f"{arch} {path} {status}\n" for arch, path, status, libc in cases))
        for arch, path, status, libc in cases:
            write(profiles / path / "effective-libc", libc)
        fake_python = self.task / "fake-python"
        write(fake_python / "pkgcore/__init__.py", "")
        write(fake_python / "pkgcore/ebuild/__init__.py", "")
        write(fake_python / "pkgcore/ebuild/profiles.py", '''from pathlib import Path
class OnDiskProfile:
    def __init__(self, root, profile):
        self.default_env = {"ELIBC": (Path(root) / profile / "effective-libc").read_text()}
''')
        events = []

        def checked(label, argv):
            events.append((label, argv))
            env = dict(os.environ, PYTHONPATH=str(fake_python), TMPDIR=str(self.task))
            return subprocess.check_output(argv, text=True, env=env, cwd=self.repo)

        selected = self.workflow.supported_profiles(f"[gentoo]\nlocation = {gentoo}\n", {"amd64", "arm64"}, checked)
        self.assertEqual({p["path"] for p in selected["selected"]}, {"named-musl-but-glibc", "arm-glibc"})
        self.assertEqual({p["path"] for p in selected["excluded"]}, {"innocent-name"})
        self.assertTrue(events)
        with self.assertRaises(self.sources.UpdateError):
            self.workflow.supported_profiles(f"[gentoo]\nlocation = {gentoo}\n", {"riscv"}, checked)

    def test_audit_is_read_only_even_with_unrelated_dirty_source_files(self):
        before = tree_bytes(self.repo)
        result = self.workflow.audit(self.repo, ["codex-bin", "chatgpt-bin"])
        self.assertTrue(all(item["update"] for item in result["packages"]))
        self.assertEqual(tree_bytes(self.repo), before)

    def test_prepare_validates_all_archives_before_first_repository_edit(self):
        before = tree_bytes(self.repo)
        self.archives["codex-bin-0.999.0-arm64.tar.gz"] = b"corrupt second architecture"
        with self.assertRaises(self.sources.UpdateError):
            self.prepared()
        self.assertEqual(tree_bytes(self.repo), before)
        self.assertEqual(json.loads((self.work / "state.json").read_text())["status"], "prepare-failed")

    def test_prepare_rejects_dirty_readme_package_or_target_cache(self):
        for path in ("README.md", "dev-util/codex-bin/Manifest", "metadata/md5-cache/dev-util/codex-bin-0.999.0"):
            with self.subTest(path=path):
                target = self.repo / path
                existed = target.exists()
                original = target.read_bytes() if existed else None
                write(target, b"user edits\n")
                before = tree_bytes(self.repo)
                with self.assertRaises(self.sources.UpdateError):
                    self.workflow.prepare(self.repo, ["codex-bin"], self.work)
                self.assertEqual(tree_bytes(self.repo), before)
                if existed:
                    target.write_bytes(original)
                else:
                    target.unlink()

    def test_verify_recovers_old_and_untracked_cache_bytes_on_success_failure_interrupt(self):
        for name, failure in (("success", None), ("error", ("emerge", self.sources.UpdateError("fake failure"))),
                              ("interrupt", ("emerge", KeyboardInterrupt()))):
            with self.subTest(name=name):
                if not hasattr(self, "state"):
                    self.prepared()
                self.failure = failure
                if failure:
                    with self.assertRaises(type(failure[1])):
                        self.verify_prepared()
                else:
                    verified = self.verify_prepared()
                    self.assertEqual(verified["status"], "verified")
                    self.assertTrue(verified["receipt"]["checks"])
                for path, data in self.old_cache.items():
                    self.assertEqual((self.repo / path).read_bytes(), data)
                self.assertFalse((self.repo / "metadata/md5-cache/unrelated/new-1").exists())
                self.assertEqual((self.repo / "dev-util/codex/Manifest").read_text(), "user source manifest edits\n")
                if failure:
                    state = json.loads(self.state_path.read_text())
                    self.assertEqual(state["status"], "verify-failed")
                    self.assertNotIn("receipt", state)
                    with self.assertRaises(self.sources.UpdateError):
                        self.workflow.publish(self.state_path, "must fail")

    def test_new_target_cache_is_protected_from_later_portage_rewrites(self):
        self.prepared()
        self.corrupt_generated_cache = True
        self.verify_prepared()
        for item in self.state["packages"]:
            expected = hashlib.md5((self.repo / item["ebuild"]).read_bytes()).hexdigest()
            self.assertIn(f"_md5_={expected}", (self.repo / item["cache"]).read_text())

    def test_verified_publication_rejects_content_drift_and_prestaged_work(self):
        self.prepared()
        self.verify_prepared()
        readme = self.repo / "README.md"
        original = readme.read_bytes()
        readme.write_bytes(original + b"unverified edit\n")
        with self.assertRaises(self.sources.UpdateError):
            self.workflow.publish(self.state_path, "must fail")
        readme.write_bytes(original)
        command(self.repo, "add", "--", "dev-util/codex/Manifest")
        with self.assertRaises(self.sources.UpdateError):
            self.workflow.publish(self.state_path, "must fail")
        self.assertEqual(command(self.repo, "diff", "--cached", "--name-only"), "dev-util/codex/Manifest")

    def test_verified_publish_commits_only_receipted_paths_and_preserves_source_work(self):
        state = self.prepared()
        verified = self.verify_prepared()
        with mock.patch("builtins.print"):
            result = self.workflow.publish(self.state_path, "Offline package update")
        self.assertEqual(result["status"], "committed")
        self.assertEqual(command(self.repo, "rev-parse", "HEAD"), result["commit"])
        committed = set(command(self.repo, "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD").splitlines())
        self.assertEqual(committed, set(state["paths"]))
        self.assertEqual((self.repo / "dev-util/codex/Manifest").read_text(), "user source manifest edits\n")
        self.assertIn("?? dev-util/codex/codex-0.171.0.ebuild", command(self.repo, "status", "--short"))
        self.assertEqual(result["receipt"], verified["receipt"])

    def test_verified_head_drift_blocks_publication(self):
        self.prepared()
        self.verify_prepared()
        command(self.repo, "-c", "commit.gpgsign=false", "commit", "--allow-empty", "-qm", "intervening commit")
        with self.assertRaises(self.sources.UpdateError):
            self.workflow.publish(self.state_path, "must fail")

    def test_reverify_regenerates_new_cache_after_allowed_ebuild_edit(self):
        self.prepared()
        self.verify_prepared()
        item = self.state["packages"][0]
        path = self.repo / item["ebuild"]
        path.write_bytes(path.read_bytes() + b"\n# reviewed packaging adjustment\n")
        result = self.verify_prepared()
        self.assertEqual(result["status"], "verified")
        self.assertIn("_md5_=" + hashlib.md5(path.read_bytes()).hexdigest(), (self.repo / item["cache"]).read_text())

    def test_push_retry_reuses_local_commit_and_reads_back_local_remote_sha(self):
        remote = self.task / "remote.git"
        command(self.task, "init", "--bare", "-q", "--template=", str(remote))
        command(self.repo, "remote", "add", "origin", str(remote))
        branch = command(self.repo, "symbolic-ref", "--short", "HEAD")
        command(self.repo, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
        self.prepared()
        self.verify_prepared()

        def fail_push(repo, argv, env=None, log=None):
            if argv[:2] == ["git", "push"]:
                raise self.sources.UpdateError("simulated disconnected local remote")
            return self.real_run(repo, argv, env, log)

        with mock.patch.object(self.workflow, "run", side_effect=fail_push), mock.patch("builtins.print"):
            with self.assertRaises(self.sources.UpdateError):
                self.workflow.publish(self.state_path, "Offline package update", push=True)
        first_commit = command(self.repo, "rev-parse", "HEAD")
        failed = json.loads(self.state_path.read_text())
        self.assertEqual(failed["status"], "committed")
        self.assertEqual(failed["commit"], first_commit)
        with mock.patch("builtins.print"):
            result = self.workflow.publish(self.state_path, "Retry must not create another commit", push=True)
        self.assertEqual(command(self.repo, "rev-parse", "HEAD"), first_commit)
        self.assertEqual(result["status"], "published")
        self.assertEqual(result["remote_sha"], first_commit)
        self.assertEqual(command(self.repo, "ls-remote", "origin", f"refs/heads/{branch}").split()[0], first_commit)

    def test_push_rejects_unrelated_local_only_commits_before_staging(self):
        remote = self.task / "remote.git"
        command(self.task, "init", "--bare", "-q", "--template=", str(remote))
        command(self.repo, "remote", "add", "origin", str(remote))
        branch = command(self.repo, "symbolic-ref", "--short", "HEAD")
        command(self.repo, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
        remote_head = command(self.repo, "ls-remote", "origin", f"refs/heads/{branch}").split()[0]
        write(self.repo / "local-only.txt", "not authorized for remote publication\n")
        command(self.repo, "add", "--", "local-only.txt")
        command(self.repo, "commit", "-qm", "Unrelated local commit")
        self.prepared()
        self.verify_prepared()
        local_head = command(self.repo, "rev-parse", "HEAD")
        with mock.patch("builtins.print"), self.assertRaises(self.sources.UpdateError):
            self.workflow.publish(self.state_path, "must fail", push=True)
        self.assertEqual(command(self.repo, "rev-parse", "HEAD"), local_head)
        self.assertEqual(command(self.repo, "diff", "--cached", "--name-only"), "")
        self.assertEqual(command(self.repo, "ls-remote", "origin", f"refs/heads/{branch}").split()[0], remote_head)

    def test_commit_hook_cannot_publish_unreceipted_file(self):
        remote = self.task / "remote.git"
        command(self.task, "init", "--bare", "-q", "--template=", str(remote))
        command(self.repo, "remote", "add", "origin", str(remote))
        branch = command(self.repo, "symbolic-ref", "--short", "HEAD")
        command(self.repo, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
        remote_head = command(self.repo, "ls-remote", "origin", f"refs/heads/{branch}").split()[0]
        self.prepared()
        self.verify_prepared()
        hooks = self.task / "hooks"
        hook = hooks / "pre-commit"
        write(hook, '#!/bin/sh\nprintf "unreviewed hook output\\n" > hook-unrelated.txt\ngit add -- hook-unrelated.txt\n')
        hook.chmod(0o755)
        command(self.repo, "config", "core.hooksPath", str(hooks))
        with mock.patch("builtins.print"), self.assertRaises(self.sources.UpdateError):
            self.workflow.publish(self.state_path, "must not reach remote", push=True)
        local_commit = command(self.repo, "rev-parse", "HEAD")
        self.assertNotEqual(local_commit, remote_head, "retain the unexpected local commit for diagnosis")
        self.assertIn("hook-unrelated.txt", command(self.repo, "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD"))
        self.assertEqual(command(self.repo, "ls-remote", "origin", f"refs/heads/{branch}").split()[0], remote_head)
        with mock.patch("builtins.print"), self.assertRaises(self.sources.UpdateError):
            self.workflow.publish(self.state_path, "retry cannot bypass receipt", push=True)
        self.assertEqual(command(self.repo, "rev-parse", "HEAD"), local_commit)
        self.assertEqual(command(self.repo, "ls-remote", "origin", f"refs/heads/{branch}").split()[0], remote_head)

    def test_noop_prepare_leaves_repo_unchanged_and_cannot_commit(self):
        item = self.upstream["codex-bin"]
        old_version = item["version"]
        item["version"] = "0.175.0"
        for asset in item["assets"]:
            old_name = asset["filename"]
            asset["filename"] = old_name.replace(old_version, item["version"])
            data = tar_bytes(codex_files(item["version"], asset["target"]))
            self.archives[asset["filename"]] = data
            asset.update(size=len(data), sha256=hashlib.sha256(data).hexdigest())
        before = tree_bytes(self.repo)
        self.prepared(["codex-bin"])
        self.assertEqual(self.state["status"], "current")
        self.assertEqual(tree_bytes(self.repo), before)
        with self.assertRaises(self.sources.UpdateError):
            self.workflow.publish(self.state_path, "No update")

    def test_readme_updates_only_selected_version_and_date_rows_without_duplicate_notes(self):
        text = (self.repo / "README.md").read_text()
        source_row = next(line for line in text.splitlines() if line.startswith("| `dev-util/codex` |"))
        items = [dict(name="codex-bin", current="0.175.0", version="0.999.0", update=True),
                 dict(name="chatgpt-bin", current="26.1204.51411", version="26.9999.1", update=True)]
        updated = self.workflow.update_readme(text, items)
        today = datetime.date.today().isoformat()
        for item in items:
            expected = f'| `dev-util/{item["name"]}` | `{item["version"]}` | {today} |'
            self.assertIn(expected, updated)
            self.assertEqual(updated.count(expected), 1)
        self.assertIn(source_row, updated)
        for item in items:
            item["current"] = item["version"]
            item["version"] = item["version"] + ".1"
        twice = self.workflow.update_readme(updated, items)
        self.assertEqual(len(twice.splitlines()), len(text.splitlines()))
        self.assertIn(source_row, twice)

    def test_direct_cli_help_does_not_create_bytecode_in_checkout(self):
        tools = self.task / "tool-copy"
        tools.mkdir()
        for name in ("update_packages.py", "package_update_workflow.py", "package_update_sources.py"):
            write(tools / name, (ROOT / "scripts" / name).read_bytes())
        before = tree_bytes(tools)
        result = subprocess.run([sys.executable, str(tools / "update_packages.py"), "--help"],
                                text=True, capture_output=True, cwd=self.repo)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(tree_bytes(tools), before)

    def test_cli_workflow_in_subprocess_with_offline_upstream_and_tools(self):
        # The child uses the real CLI parser/dispatch; only network and system tools
        # are stubbed. Publication is a local commit in the task-owned fixture repo.
        code = '''
import contextlib, io, json, sys
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path.cwd() / "tests"))
import test_package_update as acceptance
import update_packages as cli
case = acceptance.WorkflowTests("runTest")
case.setUp()
try:
    prefix = ["--repo", str(case.repo)]
    before = acceptance.tree_bytes(case.repo)
    with contextlib.redirect_stdout(io.StringIO()):
        assert cli.main(prefix + ["audit", "codex-bin", "chatgpt-bin"]) == 0
    assert acceptance.tree_bytes(case.repo) == before
    with contextlib.redirect_stdout(io.StringIO()):
        assert cli.main(prefix + ["prepare", "codex-bin", "chatgpt-bin", "--work-dir", str(case.work)]) == 0
    case.state_path = case.work / "state.json"
    case.state = json.loads(case.state_path.read_text())
    with mock.patch.object(case.workflow, "run", side_effect=case.fake_tools), contextlib.redirect_stdout(io.StringIO()):
        assert cli.main(["verify", "--state", str(case.state_path)]) == 0
    with contextlib.redirect_stdout(io.StringIO()):
        assert cli.main(["publish", "--state", str(case.state_path), "--message", "CLI fixture update"]) == 0
    assert json.loads(case.state_path.read_text())["status"] == "committed"
    print("offline CLI audit -> prepare -> verify -> publish passed")
finally:
    case.doCleanups()
'''
        result = subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("offline CLI audit -> prepare -> verify -> publish passed", result.stdout)


if __name__ == "__main__":
    unittest.main()
