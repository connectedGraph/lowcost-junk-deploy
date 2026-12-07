"""Command line interface for easypanel-cli."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import urllib.parse

from . import config
from . import db as dbmod
from .ftp import Ftp, FtpError
from .panel import Panel, PanelError
from .shell import Shell


# --------------------------------------------------------------------- helpers


def _emit(args, obj, human: str) -> None:
    if args.json:
        print(json.dumps(obj, ensure_ascii=False, indent=2))
    else:
        print(human)


def _panel(args) -> Panel:
    if args.url:
        if not args.user:
            raise SystemExit("--url requires --user")
        return Panel(args.url, args.user, config.secret({}, args.password))
    _, prof = config.get_profile(args.profile)
    return Panel(prof["url"], prof["user"], config.secret(prof, args.password))


def _profile_host(args, key: str, default_port: int) -> tuple[str, int, dict]:
    """Resolve ftp/db host from the profile, falling back to the panel host."""
    if args.url:
        prof = {}
        host = urllib.parse.urlparse(args.url).hostname or ""
        user = args.user or ""
    else:
        _, prof = config.get_profile(args.profile)
        host = prof.get(key + "_host") or urllib.parse.urlparse(prof["url"]).hostname or ""
        user = prof["user"]
    port = int(prof.get(key + "_port") or default_port)
    return host, port, {"user": user, "profile": prof}


def _password(args) -> str:
    if args.url:
        return config.secret({}, args.password)
    _, prof = config.get_profile(args.profile)
    return config.secret(prof, args.password)


def cert_summary(pem: str) -> dict | None:
    """Parse a PEM certificate with the openssl binary, if available."""
    if not pem.strip():
        return None
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".pem", delete=False) as fh:
            fh.write(pem)
            path = fh.name
        try:
            out = subprocess.run(
                ["openssl", "x509", "-noout", "-subject", "-issuer", "-dates",
                 "-fingerprint", "-sha256", "-ext", "subjectAltName", "-in", path],
                capture_output=True, text=True, timeout=10,
            )
        finally:
            os.unlink(path)
        if out.returncode != 0:
            return None
        info: dict[str, str] = {}
        for line in out.stdout.splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                info[k.strip()] = v.strip()
        san = " ".join(
            line.strip() for line in out.stdout.splitlines()
            if line.strip().startswith(("DNS:", "IP Address:"))
        )
        return {
            "subject": info.get("subject", ""),
            "issuer": info.get("issuer", ""),
            "not_before": info.get("notBefore", ""),
            "not_after": info.get("notAfter", ""),
            "sha256": info.get("sha256 Fingerprint", ""),
            "san": san,
        }
    except (OSError, subprocess.SubprocessError):
        return None


def _print_table(rows: list[dict], cols: list[str]) -> str:
    if not rows:
        return "(empty)"
    widths = {c: max(len(c), *(len(str(r.get(c, ""))) for r in rows)) for c in cols}
    lines = ["  ".join(c.ljust(widths[c]) for c in cols)]
    lines.append("  ".join("-" * widths[c] for c in cols))
    for r in rows:
        lines.append("  ".join(str(r.get(c, "")).ljust(widths[c]) for c in cols))
    return "\n".join(lines)


# ------------------------------------------------------------------- commands


def cmd_config(args) -> None:
    if args.config_cmd == "add":
        prof = {"url": args.url, "user": args.user}
        if args.password:
            prof["password"] = args.password
        for opt in ("ftp_host", "ftp_port", "db_host", "db_port", "db_name"):
            val = getattr(args, opt, None)
            if val:
                prof[opt] = val
        config.add_profile(args.name, prof)
        print(f"profile '{args.name}' saved ({config.CONFIG_FILE})")
        if not args.password:
            print("hint: export EP_PASSWORD=... or pass --password to avoid the prompt")
    elif args.config_cmd == "use":
        config.set_default(args.name)
        print(f"default profile: {args.name}")
    elif args.config_cmd == "list":
        data = config.load()
        rows = []
        for name, prof in data["profiles"].items():
            rows.append({
                "name": name,
                "default": "*" if data.get("default") == name else "",
                "url": prof.get("url", ""),
                "user": prof.get("user", ""),
                "password": "set" if prof.get("password") else "-",
            })
        _emit(args, rows, _print_table(rows, ["name", "default", "url", "user", "password"]))
    elif args.config_cmd == "show":
        name, prof = config.get_profile(args.name)
        safe = dict(prof)
        if "password" in safe:
            safe["password"] = "***"
        _emit(args, {"name": name, **safe}, f"{name}: {json.dumps(safe, ensure_ascii=False)}")
    elif args.config_cmd == "remove":
        config.remove_profile(args.name)
        print(f"profile '{args.name}' removed")


def cmd_ssl(args) -> None:
    panel = _panel(args)
    if args.ssl_cmd == "show":
        data = panel.ssl_current()
        summary = cert_summary(data["certificate"])
        if args.json:
            _emit(args, {"status": data["status"], "certificate": summary}, "")
        else:
            print(f"status: {data['status'] or 'unknown'}")
            if summary:
                print(f"subject: {summary['subject']}")
                print(f"issuer:  {summary['issuer']}")
                print(f"valid:   {summary['not_before']} -> {summary['not_after']}")
                print(f"sha256:  {summary['sha256']}")
                print(f"san:     {summary['san']}")
            else:
                print("(no certificate or openssl not available)")
    elif args.ssl_cmd == "upload":
        cert = open(args.cert, encoding="utf-8").read()
        key = open(args.key, encoding="utf-8").read()
        res = panel.ssl_upload(cert, key)
        summary = cert_summary(res["after"]["certificate"])
        _emit(
            args,
            {"status": res["after"]["status"], "certificate": summary},
            f"status: {res['after']['status']}\n"
            + (f"installed: {summary['subject']} ({summary['not_after']})" if summary else "installed"),
        )
    elif args.ssl_cmd == "https":
        out = panel.ssl_switch("sslRewrite", args.state == "on")
        _emit(args, {"state": args.state, "response": out}, f"https force: {args.state}")
    elif args.ssl_cmd == "http2":
        out = panel.ssl_switch("http2", args.state == "on")
        _emit(args, {"state": args.state, "response": out}, f"http2: {args.state}")


def cmd_domain(args) -> None:
    panel = _panel(args)
    if args.domain_cmd == "list":
        rows = panel.domains()
        _emit(args, rows, _print_table(rows, ["domain", "dir"]))
    elif args.domain_cmd == "add":
        out = panel.domain_add(args.domain, args.dir or "wwwroot")
        _emit(args, {"domain": args.domain, "response": out}, out or "added")
    elif args.domain_cmd == "del":
        out = panel.domain_del(args.domain)
        _emit(args, {"domain": args.domain, "response": out}, out or "deleted")


def cmd_ftp(args) -> None:
    host, port, ctx = _profile_host(args, "ftp", 21)
    if not host:
        raise SystemExit("cannot determine FTP host; set ftp_host in the profile")
    with Ftp(host, ctx["user"], _password(args), port) as ftp:
        if args.ftp_cmd == "ls":
            rows = ftp.ls(args.path or ".")
            _emit(args, rows, _print_table(rows, ["name", "type", "size", "modified"]))
        elif args.ftp_cmd == "get":
            local = args.local or os.path.basename(args.remote)
            ftp.get(args.remote, local)
            print(f"{args.remote} -> {local}")
        elif args.ftp_cmd == "put":
            ftp.put(args.local, args.remote)
            print(f"{args.local} -> {args.remote}")
        elif args.ftp_cmd == "rm":
            ftp.rm(args.remote)
            print(f"removed {args.remote}")
        elif args.ftp_cmd == "mkdir":
            ftp.mkdir(args.remote)
            print(f"created {args.remote}")
        elif args.ftp_cmd == "rmdir":
            ftp.rmdir(args.remote)
            print(f"removed {args.remote}")
        elif args.ftp_cmd == "mv":
            ftp.mv(args.src, args.dst)
            print(f"{args.src} -> {args.dst}")


def cmd_sql(args) -> None:
    host, port, ctx = _profile_host(args, "db", 3306)
    prof = ctx["profile"]
    database = args.database or prof.get("db_name") or ctx["user"]
    conn = dbmod.connect(host, ctx["user"], _password(args), database, port)
    try:
        if args.sql_cmd == "query":
            cols, rows = dbmod.query(conn, args.statement)
            if args.json:
                _emit(args, [dict(zip(cols, r)) for r in rows], "")
            else:
                data = [dict(zip(cols, r)) for r in rows]
                print(_print_table(data, cols) if cols else "(no result)")
        elif args.sql_cmd == "exec":
            affected = dbmod.execute(conn, args.statement)
            _emit(args, {"affected": affected}, f"affected rows: {affected}")
    finally:
        conn.close()


def cmd_php(args) -> None:
    panel = _panel(args)
    if args.php_cmd == "version":
        v = panel.php_version()
        _emit(args, {"version": v}, v or "(unknown)")
    elif args.php_cmd == "set":
        out = panel.php_set(args.version)
        _emit(args, {"version": args.version, "response": out}, out or f"php version: {args.version}")


def cmd_restart(args) -> None:
    panel = _panel(args)
    out = panel.restart()
    _emit(args, {"response": out}, out or "restart requested")


def cmd_shell(args) -> None:
    host, port, ctx = _profile_host(args, "ftp", 21)
    if not host:
        raise SystemExit("cannot determine FTP host; set ftp_host in the profile")

    def panel_factory():
        return _panel(args)

    def sql_factory():
        db_host, db_port, db_ctx = _profile_host(args, "db", 3306)
        database = db_ctx["profile"].get("db_name") or db_ctx["user"]
        return dbmod.connect(db_host, db_ctx["user"], _password(args), database, db_port)

    with Ftp(host, ctx["user"], _password(args), port) as ftp:
        Shell(ftp, panel_factory, sql_factory).run(args.command)


def cmd_status(args) -> None:
    panel = _panel(args)
    ssl = panel.ssl_current()
    summary = cert_summary(ssl["certificate"])
    data = {
        "ssl_status": ssl["status"],
        "certificate": summary,
        "domains": panel.domains(),
        "php": panel.php_version(),
    }
    if args.json:
        _emit(args, data, "")
        return
    print(f"ssl status: {data['ssl_status'] or 'unknown'}")
    if summary:
        print(f"certificate: {summary['subject']} (expires {summary['not_after']})")
    print(f"php: {data['php']}")
    print("domains:")
    for d in data["domains"]:
        print(f"  {d['domain']}  ->  {d['dir']}")


# ------------------------------------------------------------------ argparse


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="epanel", description="CLI for Kangle EasyPanel shared hosting")
    p.add_argument("--profile", "-p", help="profile name (default: configured default)")
    p.add_argument("--url", help="panel URL (overrides profile)")
    p.add_argument("--user", help="panel username (with --url)")
    p.add_argument("--password", help="panel password (with --url)")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    sub = p.add_subparsers(dest="cmd", required=True)

    # config
    c = sub.add_parser("config", help="manage connection profiles")
    csub = c.add_subparsers(dest="config_cmd", required=True)
    ca = csub.add_parser("add")
    ca.add_argument("name")
    ca.add_argument("--url", required=True)
    ca.add_argument("--user", required=True)
    ca.add_argument("--password")
    ca.add_argument("--ftp-host")
    ca.add_argument("--ftp-port", type=int)
    ca.add_argument("--db-host")
    ca.add_argument("--db-port", type=int)
    ca.add_argument("--db-name")
    csub.add_parser("list")
    cu = csub.add_parser("use")
    cu.add_argument("name")
    cs = csub.add_parser("show")
    cs.add_argument("name", nargs="?")
    cr = csub.add_parser("remove")
    cr.add_argument("name")

    # ssl
    s = sub.add_parser("ssl", help="certificate and TLS settings")
    ssub = s.add_subparsers(dest="ssl_cmd", required=True)
    ssub.add_parser("show")
    su = ssub.add_parser("upload")
    su.add_argument("cert", help="fullchain PEM")
    su.add_argument("key", help="private key PEM")
    for name in ("https", "http2"):
        sp = ssub.add_parser(name)
        sp.add_argument("state", choices=["on", "off"])

    # domain
    d = sub.add_parser("domain", help="bound domains")
    dsub = d.add_subparsers(dest="domain_cmd", required=True)
    dsub.add_parser("list")
    da = dsub.add_parser("add")
    da.add_argument("domain")
    da.add_argument("--dir")
    dd = dsub.add_parser("del")
    dd.add_argument("domain")

    # ftp
    f = sub.add_parser("ftp", help="file operations over FTP")
    fsub = f.add_subparsers(dest="ftp_cmd", required=True)
    fl = fsub.add_parser("ls")
    fl.add_argument("path", nargs="?")
    fg = fsub.add_parser("get")
    fg.add_argument("remote")
    fg.add_argument("local", nargs="?")
    fp = fsub.add_parser("put")
    fp.add_argument("local")
    fp.add_argument("remote")
    fr = fsub.add_parser("rm")
    fr.add_argument("remote")
    fm = fsub.add_parser("mkdir")
    fm.add_argument("remote")
    frd = fsub.add_parser("rmdir")
    frd.add_argument("remote")
    fmv = fsub.add_parser("mv")
    fmv.add_argument("src")
    fmv.add_argument("dst")

    # sql
    q = sub.add_parser("sql", help="MySQL access (requires pymysql)")
    qsub = q.add_subparsers(dest="sql_cmd", required=True)
    qq = qsub.add_parser("query")
    qq.add_argument("statement")
    qq.add_argument("--database")
    qe = qsub.add_parser("exec")
    qe.add_argument("statement")
    qe.add_argument("--database")

    # php
    ph = sub.add_parser("php", help="PHP version")
    phsub = ph.add_subparsers(dest="php_cmd", required=True)
    phsub.add_parser("version")
    phs = phsub.add_parser("set")
    phs.add_argument("version")

    sh = sub.add_parser("shell", help="interactive pseudo-shell over FTP")
    sh.add_argument("-c", "--command", help="run one command and exit")
    sub.add_parser("restart", help="restart the site process")
    sub.add_parser("status", help="summary of ssl, domains and php")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.cmd == "config":
            cmd_config(args)
        elif args.cmd == "ssl":
            cmd_ssl(args)
        elif args.cmd == "domain":
            cmd_domain(args)
        elif args.cmd == "ftp":
            cmd_ftp(args)
        elif args.cmd == "sql":
            cmd_sql(args)
        elif args.cmd == "php":
            cmd_php(args)
        elif args.cmd == "shell":
            cmd_shell(args)
        elif args.cmd == "restart":
            cmd_restart(args)
        elif args.cmd == "status":
            cmd_status(args)
    except (PanelError, FtpError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
