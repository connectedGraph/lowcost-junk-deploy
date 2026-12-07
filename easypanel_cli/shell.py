"""Interactive pseudo-shell over the panel's FTP account.

Shared hosting has no SSH and PHP's exec is disabled, so this REPL exposes the
operations that do work: file transfer/editing over FTP, SQL over MySQL, and a
few panel actions. It is deliberately small and predictable.
"""

from __future__ import annotations

import os
import posixpath
import subprocess
import sys
import tempfile

from . import db as dbmod
from .ftp import Ftp


HELP = """\
commands:
  ls [path]            list a directory
  cd [path]            change directory (default /)
  pwd                  print working directory
  cat <file>           print a remote file
  get <remote> [local] download a file
  put <local> [remote] upload a file
  edit <file>          edit remotely with $EDITOR (download, edit, upload)
  rm <file>            delete a file
  mkdir <dir>          create a directory
  rmdir <dir>          remove an empty directory
  mv <src> <dst>       rename/move
  sql <statement>      run SQL (select/show/desc => query, else exec)
  ssl                  show the current certificate
  php [version]        show or switch PHP version
  restart              restart the site process
  status               summary
  help                 this text
  exit / quit          leave
"""


def _norm(base: str, path: str) -> str:
    if not path:
        return base
    if path.startswith("/"):
        return posixpath.normpath(path)
    return posixpath.normpath(posixpath.join(base, path))


class Shell:
    def __init__(self, ftp: Ftp, panel_factory, sql_factory):
        self.ftp = ftp
        self.cwd = "/"
        self._panel = None
        self._panel_factory = panel_factory
        self._sql_factory = sql_factory

    # ------------------------------------------------------------- helpers

    def panel(self):
        if self._panel is None:
            self._panel = self._panel_factory()
        return self._panel

    def _table(self, rows: list[dict], cols: list[str]) -> str:
        if not rows:
            return "(empty)"
        widths = {c: max(len(c), *(len(str(r.get(c, ""))) for r in rows)) for c in cols}
        out = ["  ".join(c.ljust(widths[c]) for c in cols),
               "  ".join("-" * widths[c] for c in cols)]
        for r in rows:
            out.append("  ".join(str(r.get(c, "")).ljust(widths[c]) for c in cols))
        return "\n".join(out)

    # ------------------------------------------------------------- commands

    def execute(self, line: str) -> bool:
        """Run one command line; returns False to exit."""
        parts = line.strip().split()
        if not parts:
            return True
        cmd, args = parts[0].lower(), parts[1:]

        if cmd in ("exit", "quit", "q"):
            return False
        if cmd in ("help", "?"):
            print(HELP)
            return True
        if cmd == "pwd":
            print(self.cwd)
            return True

        if cmd in ("ls", "ll", "dir"):
            target = _norm(self.cwd, args[0] if args else "")
            rows = self.ftp.ls(target)
            rows.sort(key=lambda r: (r["type"] != "dir", r["name"]))
            print(self._table(rows, ["name", "type", "size", "modified"]))
            return True

        if cmd == "cd":
            target = _norm(self.cwd, args[0] if args else "/")
            rows = self.ftp.ls(target)  # raises if missing
            self.cwd = target
            return True

        if cmd == "cat":
            if not args:
                print("usage: cat <file>")
                return True
            remote = _norm(self.cwd, args[0])
            fd, tmp = tempfile.mkstemp()
            os.close(fd)
            try:
                self.ftp.get(remote, tmp)
                with open(tmp, encoding="utf-8", errors="replace") as fh:
                    sys.stdout.write(fh.read())
            finally:
                os.unlink(tmp)
            return True

        if cmd == "get":
            if not args:
                print("usage: get <remote> [local]")
                return True
            remote = _norm(self.cwd, args[0])
            local = args[1] if len(args) > 1 else os.path.basename(remote)
            self.ftp.get(remote, local)
            print(f"{remote} -> {local}")
            return True

        if cmd == "put":
            if not args:
                print("usage: put <local> [remote]")
                return True
            local = args[0]
            remote = _norm(self.cwd, args[1] if len(args) > 1 else os.path.basename(local))
            self.ftp.put(local, remote)
            print(f"{local} -> {remote}")
            return True

        if cmd == "edit":
            if not args:
                print("usage: edit <file>")
                return True
            remote = _norm(self.cwd, args[0])
            fd, tmp = tempfile.mkstemp(suffix=posixpath.basename(remote))
            os.close(fd)
            try:
                try:
                    self.ftp.get(remote, tmp)
                except Exception:
                    pass  # new file
                editor = os.environ.get("EDITOR") or os.environ.get("VISUAL") or "nano"
                subprocess.call([editor, tmp])
                self.ftp.put(tmp, remote)
                print(f"saved {remote}")
            finally:
                os.unlink(tmp)
            return True

        if cmd == "rm":
            if not args:
                print("usage: rm <file>")
                return True
            self.ftp.rm(_norm(self.cwd, args[0]))
            print("removed")
            return True

        if cmd == "mkdir":
            if not args:
                print("usage: mkdir <dir>")
                return True
            self.ftp.mkdir(_norm(self.cwd, args[0]))
            print("created")
            return True

        if cmd == "rmdir":
            if not args:
                print("usage: rmdir <dir>")
                return True
            self.ftp.rmdir(_norm(self.cwd, args[0]))
            print("removed")
            return True

        if cmd == "mv":
            if len(args) < 2:
                print("usage: mv <src> <dst>")
                return True
            self.ftp.mv(_norm(self.cwd, args[0]), _norm(self.cwd, args[1]))
            print("moved")
            return True

        if cmd == "sql":
            statement = line.strip()[3:].strip()
            if not statement:
                print("usage: sql <statement>")
                return True
            conn = self._sql_factory()
            try:
                head = statement.split(None, 1)[0].lower()
                if head in ("select", "show", "desc", "describe", "explain"):
                    cols, rows = dbmod.query(conn, statement)
                    print(self._table([dict(zip(cols, r)) for r in rows], cols))
                else:
                    affected = dbmod.execute(conn, statement)
                    print(f"affected rows: {affected}")
            finally:
                conn.close()
            return True

        if cmd == "ssl":
            data = self.panel().ssl_current()
            print(f"status: {data['status'] or 'unknown'}")
            print(data["certificate"][:400] or "(no certificate)")
            return True

        if cmd == "php":
            p = self.panel()
            if args:
                print(p.php_set(args[0]) or f"php: {args[0]}")
            else:
                print(p.php_version() or "(unknown)")
            return True

        if cmd == "restart":
            print(self.panel().restart() or "restart requested")
            return True

        if cmd == "status":
            p = self.panel()
            ssl = p.ssl_current()
            print(f"ssl: {ssl['status'] or 'unknown'}")
            print(f"php: {p.php_version()}")
            for d in p.domains():
                print(f"  {d['domain']} -> {d['dir']}")
            return True

        print(f"unknown command: {cmd} (try help)")
        return True

    # ---------------------------------------------------------------- loop

    def run(self, once: str | None = None) -> int:
        if once is not None:
            return 0 if self.execute(once) else 0
        print("easypanel-cli pseudo-shell — type 'help' for commands, 'exit' to leave")
        try:
            while True:
                try:
                    line = input(f"epanel:{self.cwd}> ")
                except EOFError:
                    print()
                    break
                if not self.execute(line):
                    break
        except KeyboardInterrupt:
            print()
        return 0
