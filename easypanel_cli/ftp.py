"""FTP helpers for shared hosts (Pure-FTPd in front of the panel)."""

from __future__ import annotations

import ftplib
import os


class FtpError(Exception):
    pass


class Ftp:
    def __init__(self, host: str, user: str, password: str, port: int = 21, timeout: int = 30):
        self.host = host
        self.user = user
        self.password = password
        self.port = port
        self.timeout = timeout
        self._ftp: ftplib.FTP | None = None

    def __enter__(self) -> "Ftp":
        self.connect()
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def connect(self) -> None:
        try:
            self._ftp = ftplib.FTP()
            self._ftp.connect(self.host, self.port, timeout=self.timeout)
            self._ftp.login(self.user, self.password)
            self._ftp.encoding = "utf-8"
        except (ftplib.all_errors, OSError) as exc:
            raise FtpError(f"FTP connect failed: {exc}") from exc

    def close(self) -> None:
        if self._ftp is not None:
            try:
                self._ftp.quit()
            except Exception:
                pass
            self._ftp = None

    def ls(self, path: str = ".") -> list[dict]:
        assert self._ftp is not None
        rows = []
        try:
            for name, facts in self._ftp.mlsd(path):
                if name in (".", ".."):
                    continue
                rows.append(
                    {
                        "name": name,
                        "type": facts.get("type", ""),
                        "size": int(facts["size"]) if facts.get("size", "").isdigit() else None,
                        "modified": facts.get("modify", ""),
                    }
                )
        except ftplib.error_perm:
            # Fall back to LIST for servers without MLSD.
            lines = []
            self._ftp.retrlines(f"LIST {path}", lines.append)
            for line in lines:
                parts = line.split(None, 8)
                if len(parts) < 9:
                    continue
                rows.append(
                    {
                        "name": parts[8],
                        "type": "dir" if line.startswith("d") else "file",
                        "size": int(parts[4]) if parts[4].isdigit() else None,
                        "modified": "",
                    }
                )
        return rows

    def get(self, remote: str, local: str) -> None:
        assert self._ftp is not None
        with open(local, "wb") as fh:
            self._ftp.retrbinary(f"RETR {remote}", fh.write)

    def put(self, local: str, remote: str) -> None:
        assert self._ftp is not None
        with open(local, "rb") as fh:
            self._ftp.storbinary(f"STOR {remote}", fh)

    def rm(self, remote: str) -> None:
        assert self._ftp is not None
        self._ftp.delete(remote)

    def mkdir(self, remote: str) -> None:
        assert self._ftp is not None
        self._ftp.mkd(remote)

    def rmdir(self, remote: str) -> None:
        assert self._ftp is not None
        self._ftp.rmd(remote)

    def mv(self, src: str, dst: str) -> None:
        assert self._ftp is not None
        self._ftp.rename(src, dst)

    def size(self, remote: str) -> int | None:
        assert self._ftp is not None
        try:
            return self._ftp.size(remote)
        except ftplib.all_errors:
            return None
