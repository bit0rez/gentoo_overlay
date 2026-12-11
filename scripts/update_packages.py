#!/usr/bin/env python3
"""Explicit audit, prepare, verify and publication commands for this overlay."""
import argparse
import json
from pathlib import Path
import sys
import tarfile
import urllib.error

sys.dont_write_bytecode = True

import package_update_sources as sources
import package_update_workflow as workflow


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("audit", "prepare"):
        sub = commands.add_parser(name)
        sub.add_argument("packages", nargs="+", choices=sources.PACKAGES)
        if name == "prepare":
            sub.add_argument("--work-dir", type=Path)
    for name in ("verify", "publish"):
        sub = commands.add_parser(name)
        sub.add_argument("--state", type=Path, required=True)
        if name == "publish":
            sub.add_argument("--message", required=True)
            sub.add_argument("--push", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "audit":
            result = workflow.audit(args.repo, args.packages)
        elif args.command == "prepare":
            result = workflow.prepare(args.repo, args.packages, args.work_dir)
        elif args.command == "verify":
            result = workflow.verify(args.state)
        else:
            result = workflow.publish(args.state, args.message, args.push)
        if "work" in result:
            result["state_file"] = str(Path(result["work"]) / "state.json")
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    except KeyboardInterrupt:
        print("Interrupted; inspect the retained task directory and state.json before recovery.", file=sys.stderr)
        return 130
    except (sources.UpdateError, OSError, ValueError, KeyError, TypeError, tarfile.TarError, urllib.error.URLError) as exc:
        print(f"Package update failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
