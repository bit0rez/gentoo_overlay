"""Official metadata and the two supported binary package contracts (stdlib only)."""
from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import struct
import tarfile
import urllib.request


class UpdateError(RuntimeError):
    pass


APT_ROOT = "https://persistent.oaistatic.com/codex-app-prod/linux/deb/"
APT_INDEX = APT_ROOT + "dists/stable/main/binary-amd64/Packages"
GITHUB = "https://api.github.com/repos/openai/codex/releases/latest"
PACKAGES = ("codex-bin", "chatgpt-bin")


def require(condition, message):
    if not condition:
        raise UpdateError(message)


def fetch_bytes(url):
    request = urllib.request.Request(url, headers={"User-Agent": "bit0rez-package-updater/1", "Accept": "application/vnd.github+json" if url == GITHUB else "*/*"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def paragraphs(text):
    result = []
    for paragraph in text.strip().split("\n\n"):
        fields = {}
        for line in paragraph.splitlines():
            if line and not line[0].isspace() and ": " in line:
                key, value = line.split(": ", 1)
                fields[key] = value
        result.append(fields)
    return result


def version_key(version):
    require(bool(re.fullmatch(r"\d+(?:\.\d+)+", version)), f"Unsupported version: {version}")
    return tuple(map(int, version.split(".")))


def latest(name):
    require(name in PACKAGES, f"Unsupported package: {name}")
    if name == "codex-bin":
        release = json.loads(fetch_bytes(GITHUB))
        require(not release.get("prerelease") and not release.get("draft"), "Latest Codex is not a stable release")
        tag = release["tag_name"]
        require(tag.startswith("rust-v"), f"Unexpected release tag: {tag}")
        version = tag[6:]
        version_key(version)
        assets = []
        for arch, target in (("amd64", "x86_64-unknown-linux-musl"), ("arm64", "aarch64-unknown-linux-musl")):
            filename = f"codex-package-{target}.tar.gz"
            matches = [a for a in release["assets"] if a["name"] == filename]
            require(len(matches) == 1, f"Missing or duplicate official asset: {filename}")
            a = matches[0]
            digest = a.get("digest", "")
            require(bool(re.fullmatch(r"sha256:[0-9a-f]{64}", digest)), f"Missing official SHA256: {filename}")
            url = f"https://github.com/openai/codex/releases/download/{tag}/{filename}"
            require(a["browser_download_url"] == url, "Unexpected Codex asset URL")
            assets.append(dict(url=url, filename=f"codex-bin-{version}-{arch}.tar.gz", size=a["size"], sha256=digest[7:], arch=arch, target=target))
    else:
        records = [p for p in paragraphs(fetch_bytes(APT_INDEX).decode()) if p.get("Package") == "chatgpt" and p.get("Architecture") == "amd64"]
        require(bool(records), "No ChatGPT amd64 package in official index")
        p = max(records, key=lambda p: version_key(p["Version"]))
        version = p["Version"]
        expected = f"pool/main/c/chatgpt/chatgpt_{version}_amd64.deb"
        require(p["Filename"] == expected, "ChatGPT Filename contract changed")
        assets = [dict(url=APT_ROOT + expected, filename=f"chatgpt-{version}.deb", size=int(p["Size"]), sha256=p["SHA256"], arch="amd64")]
    for a in assets:
        require(isinstance(a["size"], int) and a["size"] > 0 and bool(re.fullmatch(r"[0-9a-f]{64}", a["sha256"])), "Invalid official size/checksum")
    return dict(name=name, version=version, assets=assets)


def hash_file(path, algorithm="sha256"):
    h = hashlib.new(algorithm)
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def download(asset, work):
    path = Path(work) / asset["filename"]
    require(path.parent == Path(work), "Unsafe download filename")
    if not path.exists():
        request = urllib.request.Request(asset["url"], headers={"User-Agent": "bit0rez-package-updater/1"})
        partial = path.with_suffix(path.suffix + ".partial")
        with urllib.request.urlopen(request, timeout=120) as source, partial.open("wb") as target:
            total = 0
            while chunk := source.read(1024 * 1024):
                total += len(chunk)
                require(total <= asset["size"], "Download exceeds official size")
                target.write(chunk)
        partial.replace(path)
    require(path.stat().st_size == asset["size"], f"Official size mismatch: {path.name}")
    require(hash_file(path) == asset["sha256"], f"Official SHA256 mismatch: {path.name}")
    return path


def safe_name(name):
    while name.startswith("./"):
        name = name[2:]
    p = PurePosixPath(name)
    require(not p.is_absolute() and ".." not in p.parts, f"Unsafe archive member: {name}")
    return str(p)


def members(tar):
    result = {}
    for member in tar.getmembers() if hasattr(tar, "getmembers") else tar:
        name = safe_name(member.name)
        require(name not in result, f"Duplicate archive member: {name}")
        require(member.isfile() or member.isdir() or member.issym() or member.islnk(), f"Unsupported archive member: {name}")
        if member.issym() or member.islnk():
            link = PurePosixPath(member.linkname)
            require(not link.is_absolute(), f"Absolute archive link: {name}")
            stack = list(PurePosixPath(name).parent.parts) if member.issym() else []
            for part in link.parts:
                if part == "..":
                    require(bool(stack), f"Escaping archive link: {name}")
                    stack.pop()
                elif part != ".":
                    stack.append(part)
        result[name] = member
    def resolve(name, visited):
        require(name not in visited, f"Cyclic archive link: {name}")
        require(name in result, f"Dangling archive link: {name}")
        member = result[name]
        if not (member.issym() or member.islnk()):
            return
        stack = list(PurePosixPath(name).parent.parts) if member.issym() else []
        for part in PurePosixPath(member.linkname).parts:
            if part == "..":
                stack.pop()
            elif part != ".":
                stack.append(part)
        resolve("/".join(stack), visited | {name})
    for name, member in result.items():
        if member.issym() or member.islnk():
            resolve(name, set())
    return result


def content(tar, entries, name):
    require(name in entries and entries[name].isfile(), f"Missing regular archive file: {name}")
    stream = tar.extractfile(entries[name])
    require(stream is not None, f"Cannot read archive file: {name}")
    return stream.read()


def scan_tar(tar, capture):
    """One decompression pass: hash payloads, retain headers and small metadata only."""
    listing, hashes, headers, bodies = [], {}, {}, {}
    for member in tar:
        listing.append(member)
        name = safe_name(member.name)
        if not member.isfile():
            continue
        digest, chunks, total = hashlib.sha256(), [], 0
        with tar.extractfile(member) as stream:
            while chunk := stream.read(1024 * 1024):
                if total == 0:
                    headers[name] = chunk[:20]
                total += len(chunk)
                digest.update(chunk)
                if name in capture:
                    require(total <= 4 * 1024 * 1024, f"Unexpectedly large metadata: {name}")
                    chunks.append(chunk)
        hashes[name] = digest.hexdigest()
        if name in capture:
            bodies[name] = b"".join(chunks)
    return members(listing), hashes, headers, bodies


def scanned_executable(entries, headers, name, machine):
    require(name in entries and entries[name].isfile() and entries[name].mode & 0o111, f"Missing executable: {name}")
    header = headers.get(name, b"")
    require(len(header) == 20 and header[:6] == b"\x7fELF\x02\x01" and struct.unpack("<H", header[18:20])[0] == machine, f"Wrong ELF architecture: {name}")


def inspect_codex(path, version, target):
    with tarfile.open(path, "r|gz") as tar:
        entries, hashes, headers, bodies = scan_tar(tar, {"codex-package.json", "codex-resources/voice/manifest.json", "codex-resources/voice/runtime.json"})
        require("codex-package.json" in bodies and "codex-resources/voice/manifest.json" in bodies, "Missing Codex metadata")
        package = json.loads(bodies["codex-package.json"])
        require(package.get("version") == version and package.get("target") == target, "Codex package version/target contract changed")
        for key, value in dict(layoutVersion=1, entrypoint="bin/codex", execServer="bin/codex-exec-server", resourcesDir="codex-resources", pathDir="codex-path", variant="codex").items():
            require(package.get(key) == value, f"Codex {key} contract changed")
        require(all(n == "." or n.split("/")[0] in {"bin", "codex-path", "codex-resources", "codex-package.json"} for n in entries), "New Codex top-level payload requires ebuild review")
        for directory in ("bin", "codex-path", "codex-resources"):
            require(any(n.startswith(directory + "/") for n in entries), f"Missing Codex directory: {directory}")
        for name in ("bin/codex", "bin/codex-code-mode-host", "bin/codex-exec-server"):
            scanned_executable(entries, headers, name, 62 if target.startswith("x86_64") else 183)
        voice = json.loads(bodies["codex-resources/voice/manifest.json"])
        require(voice.get("schemaVersion") == 1 and voice.get("appVersion") == version and voice.get("appTarget") == target and voice.get("voiceTarget") == target.replace("musl", "gnu"), "Codex voice manifest contract changed")
        require(isinstance(voice.get("sha256"), dict) and bool(voice["sha256"]), "Missing voice SHA256 map")
        for name, digest in voice["sha256"].items():
            require(safe_name(name) == name and hashes.get(name) == digest, f"Codex internal checksum mismatch: {name}")
        runtime_path = "codex-resources/voice/runtime.json"
        require(runtime_path in voice["sha256"] and runtime_path in bodies, "Missing checksummed Codex voice runtime")
        runtime = json.loads(bodies[runtime_path])
        require(runtime.get("schemaVersion") == 1 and runtime.get("target") == voice["voiceTarget"] and isinstance(runtime.get("libraries"), list) and bool(runtime["libraries"]), "Codex voice runtime contract changed")
        for library in runtime["libraries"]:
            name = library["path"]
            require(safe_name(name) == name and name.startswith("lib/"), "Unsafe voice library path")
            full = "codex-resources/voice/" + name
            require(hashes.get(full) == library["sha256"] == voice["sha256"].get(full), f"Voice library checksum mismatch: {name}")
        return {"files": len(entries), "voice_hashes": len(voice["sha256"])}


def ar_members(path):
    """Read Debian ar members without extracting any path to disk."""
    with Path(path).open("rb") as stream:
        require(stream.read(8) == b"!<arch>\n", "Not a Debian ar archive")
        while header := stream.read(60):
            require(len(header) == 60 and header[58:] == b"`\n", "Malformed ar header")
            name = header[:16].decode("ascii").strip().rstrip("/")
            size = int(header[48:58])
            require(size >= 0, "Negative ar member size")
            data = stream.read(size)
            require(len(data) == size, "Truncated ar member")
            if size % 2:
                require(len(stream.read(1)) == 1, "Truncated ar padding")
            yield name, data


def inspect_chatgpt(path, version):
    archive = {}
    for name, data in ar_members(path):
        require(name not in archive, f"Duplicate Debian ar member: {name}")
        archive[name] = data
    require(archive.get("debian-binary") == b"2.0\n", "Unsupported Debian archive version")
    controls = [n for n in archive if n.startswith("control.tar.")]
    datas = [n for n in archive if n.startswith("data.tar.")]
    require(len(controls) == len(datas) == 1, "Missing/ambiguous Debian control/data archive")
    with tarfile.open(fileobj=io.BytesIO(archive[controls[0]]), mode="r:*") as tar:
        entries = members(tar)
        control = paragraphs(content(tar, entries, "control").decode())[0]
        require(control.get("Package") == "chatgpt" and control.get("Version") == version and control.get("Architecture") == "amd64", "ChatGPT control version/architecture mismatch")
    required = {"usr/share/applications/chatgpt.desktop", "usr/share/pixmaps/chatgpt.png", "etc/apparmor.d/chatgpt", "usr/share/doc/chatgpt/copyright", "usr/lib/chatgpt/codex-launcher"}
    with tarfile.open(fileobj=io.BytesIO(archive[datas[0]]), mode="r|*") as tar:
        entries, hashes, headers, bodies = scan_tar(tar, required)
        scanned_executable(entries, headers, "usr/lib/chatgpt/ChatGPT", 62)
        launcher = "usr/lib/chatgpt/codex-launcher"
        require(launcher in entries and entries[launcher].mode & 0o111, "ChatGPT launcher must be executable")
        expected = '#!/bin/sh\nexec "$(dirname "$(readlink -f "$0")")/ChatGPT" "$@"\n'
        require(bodies.get(launcher, b"").decode() == expected, "ChatGPT launcher contract changed")
        for name in ("usr/share/applications/chatgpt.desktop", "usr/share/pixmaps/chatgpt.png", "etc/apparmor.d/chatgpt", "usr/share/doc/chatgpt/copyright"):
            require(name in bodies, f"Missing required ChatGPT file: {name}")
        return {"files": len(entries), "desktop": bodies["usr/share/applications/chatgpt.desktop"].decode()}


def inspect_asset(name, path, version, asset):
    return inspect_codex(path, version, asset["target"]) if name == "codex-bin" else inspect_chatgpt(path, version)
