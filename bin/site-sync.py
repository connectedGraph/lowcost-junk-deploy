#!/usr/bin/env python3
"""Mirror a local directory to an EasyPanel FTP account (standard library only).

    site-sync.py ./dist /wwwroot/site
    site-sync.py ./dist /wwwroot/site --profile crzhong --dry-run
    site-sync.py ./dist /wwwroot/site --delete

Credentials come from the profile written by `epanel config add`
(~/.config/easypanel-cli/config.json), or from --host/--user/--password,
or from the EP_PASSWORD environment variable.

Only changed files are uploaded (size + mtime; --size-only compares size alone).
--delete removes remote files that no longer exist locally; it is off by default.
"""

from __future__ import annotations

import argparse
import calendar
import fnmatch
import ftplib
import getpass
import json
import os
import posixpath
import sys
import time
from urllib.parse import urlparse

CONFIG_FILE = os.path.expanduser("~/.config/easypanel-cli/config.json")

SKIP_DIRS = {".git", ".svn", "node_modules", "__pycache__", ".idea", ".vscode", ".cache", ".venv", "venv"}
SKIP_PATTERNS = ("*.pyc", "*.swp", "*.swo", "*~", ".#*", "*.tmp")
SKIP_NAMES = {".DS_Store", "Thumbs.db"}


def skip_dir(name: str) -> bool:
    return name in SKIP_DIRS or name.startswith(".git")


def skip_file(name: str) -> bool:
    if name in SKIP_NAMES:
        return True
    return any(fnmatch.fnmatch(name, pat) for pat in SKIP_PATTERNS)


def load_profile(name: str | None) -> tuple[str | None, dict]:
    try:
        with open(CONFIG_FILE, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return name, {}
    except (OSError, ValueError) as exc:
        raise SystemExit(f"cannot read {CONFIG_FILE}: {exc}")
    profiles = data.get("profiles") or {}
    name = name or data.get("default")
    if not name:
        return None, {}
    if name not in profiles:
        raise SystemExit(f"profile {name!r} not found; see `epanel config list`")
    return name, profiles[name]


def resolve(args) -> tuple[str, int, str, str]:
    name, prof = load_profile(args.profile)
    host = args.host or prof.get("ftp_host")
    if not host:
        url = prof.get("url") or ""
        host = urlparse(url).hostname or ""
    user = args.user or prof.get("user") or ""
    port = int(args.port or prof.get("ftp_port") or 21)
    password = args.password or os.environ.get("EP_PASSWORD") or prof.get("password")
    if not host:
        raise SystemExit("no FTP host: pass --host or add a profile with `epanel config add`")
    if not user:
        raise SystemExit("no FTP user: pass --user or add a profile")
    if not password:
        password = getpass.getpass(f"FTP password for {user}@{host}: ")
    return host, port, user, password


def remote_root(path: str) -> str:
    if not path.startswith("/"):
        path = "/" + path
    return posixpath.normpath(path)


def iter_local(root: str):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not skip_dir(d))
        for name in sorted(filenames):
            if skip_file(name):
                continue
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root).replace(os.sep, "/")
            yield full, rel


def remote_facts(ftp: ftplib.FTP, path: str):
    try:
        size = ftp.size(path)
    except ftplib.error_perm:
        return None
    if size is None:
        return None
    mtime = None
    try:
        resp = ftp.sendcmd("MDTM " + path)
        if resp.startswith("213"):
            mtime = calendar.timegm(time.strptime(resp[4:].strip(), "%Y%m%d%H%M%S"))
    except (ftplib.error_perm, ValueError):
        pass
    return size, mtime


def dir_exists(ftp: ftplib.FTP, path: str) -> bool:
    try:
        current = ftp.pwd()
    except ftplib.all_errors:
        current = "/"
    try:
        ftp.cwd(path)
        return True
    except ftplib.error_perm:
        return False
    finally:
        try:
            ftp.cwd(current)
        except ftplib.error_perm:
            pass


def ensure_dir(ftp: ftplib.FTP, path: str, made: set[str], dry_run: bool) -> None:
    if path in ("", "/") or path in made:
        return
    parent = posixpath.dirname(path)
    if parent and parent != path:
        ensure_dir(ftp, parent, made, dry_run)
    if dry_run:
        if not dir_exists(ftp, path):
            print(f"! mkdir {path}")
        made.add(path)
        return
    try:
        ftp.mkd(path)
        print(f"! mkdir {path}")
    except ftplib.error_perm:
        pass  # already exists, or no permission (the STOR below will tell)
    made.add(path)


def set_mtime(ftp: ftplib.FTP, path: str, mtime: float) -> bool:
    stamp = time.strftime("%Y%m%d%H%M%S", time.gmtime(mtime))
    try:
        ftp.sendcmd(f"MFMT {stamp} {path}")
        return True
    except ftplib.error_perm:
        return False


def remote_walk(ftp: ftplib.FTP, root: str):
    """Yield file paths under root. Silently stops if MLSD is unsupported."""
    stack = [root]
    while stack:
        current = stack.pop()
        try:
            entries = list(ftp.mlsd(current))
        except (ftplib.error_perm, ftplib.error_temp, AttributeError):
            return
        for name, facts in entries:
            if name in (".", ".."):
                continue
            path = posixpath.join(current, name)
            kind = facts.get("type")
            if kind == "dir":
                stack.append(path)
            elif kind in ("file", None):
                yield path


def human(size: int) -> str:
    value = float(size)
    for unit in ("B", "K", "M", "G"):
        if value < 1024 or unit == "G":
            return f"{value:.0f}{unit}" if unit == "B" else f"{value:.1f}{unit}"
        value /= 1024
    return f"{size}B"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Mirror a local directory to EasyPanel FTP")
    parser.add_argument("local", help="local directory")
    parser.add_argument("remote", help="remote directory, e.g. /wwwroot/site")
    parser.add_argument("--profile", "-p", help="epanel profile name")
    parser.add_argument("--host", help="FTP host (real IP recommended)")
    parser.add_argument("--port", type=int)
    parser.add_argument("--user")
    parser.add_argument("--password")
    parser.add_argument("--delete", action="store_true", help="delete remote files missing locally")
    parser.add_argument("--dry-run", action="store_true", help="show actions without changing anything")
    parser.add_argument("--size-only", action="store_true", help="compare size, ignore mtime")
    parser.add_argument("--verbose", "-v", action="store_true")
    args = parser.parse_args(argv)

    if not os.path.isdir(args.local):
        raise SystemExit(f"not a directory: {args.local}")

    host, port, user, password = resolve(args)
    root = remote_root(args.remote)
    print(f"==> {args.local}  ->  ftp://{user}@{host}:{port}{root}")

    ftp = ftplib.FTP(timeout=30)
    ftp.encoding = "utf-8"
    try:
        ftp.connect(host, port)
        ftp.login(user, password)
        ftp.set_pasv(True)
        try:
            ftp.voidcmd("TYPE I")
        except ftplib.error_perm:
            pass

        made: set[str] = set()
        local_rel: set[str] = set()
        uploaded = skipped = failed = 0
        mtime_ok = True

        for full, rel in iter_local(args.local):
            local_rel.add(rel)
            remote = posixpath.join(root, rel)
            size = os.path.getsize(full)
            mtime = os.path.getmtime(full)
            facts = remote_facts(ftp, remote)
            if facts is not None:
                rsize, rmtime = facts
                same_size = rsize == size
                if same_size and (args.size_only or not mtime_ok or rmtime is None
                                  or abs(rmtime - mtime) <= 2):
                    skipped += 1
                    if args.verbose:
                        print(f"= {rel}")
                    continue

            ensure_dir(ftp, posixpath.dirname(remote), made, args.dry_run)
            if args.dry_run:
                print(f"+ {rel} ({human(size)}, dry-run)")
                uploaded += 1
                continue
            try:
                with open(full, "rb") as fh:
                    ftp.storbinary("STOR " + remote, fh, blocksize=64 * 1024)
                print(f"+ {rel} ({human(size)})")
                uploaded += 1
                if not set_mtime(ftp, remote, mtime):
                    mtime_ok = False
            except (ftplib.error_perm, OSError) as exc:
                print(f"! {rel}: {exc}", file=sys.stderr)
                failed += 1

        deleted = 0
        if args.delete:
            for remote in remote_walk(ftp, root):
                rel = remote[len(root):].lstrip("/") if remote.startswith(root) else remote
                if rel in local_rel:
                    continue
                if args.dry_run:
                    print(f"- {rel} (dry-run)")
                    deleted += 1
                    continue
                try:
                    ftp.delete(remote)
                    print(f"- {rel}")
                    deleted += 1
                except ftplib.error_perm as exc:
                    print(f"! delete {rel}: {exc}", file=sys.stderr)
                    failed += 1
    finally:
        try:
            ftp.quit()
        except Exception:
            ftp.close()

    print(f"==> uploaded {uploaded}, skipped {skipped}, deleted {deleted}, failed {failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
