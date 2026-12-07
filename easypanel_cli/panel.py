"""HTTP client for the Kangle EasyPanel virtual-host panel.

Tested against the panel used by crzhong shared hosting
(`/vhost/index.php?c=...&a=...` style routes).  Standard library only.
"""

from __future__ import annotations

import http.cookiejar
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request


class PanelError(Exception):
    """Raised when the panel returns an error or the session cannot be used."""


def normalize_base(url: str) -> str:
    """Accept https://host:4412, https://host:4412/vhost or the full index.php."""
    url = url.strip().rstrip("/")
    if url.endswith(".php"):
        return url
    if url.endswith("/vhost"):
        return url + "/index.php"
    if "/vhost/" in url:
        return url
    return url + "/vhost/index.php"


def _extract_textarea(html: str, name: str) -> str:
    m = re.search(
        r"<textarea[^>]*name=['\"]%s['\"][^>]*>(.*?)</textarea>" % re.escape(name),
        html,
        re.S | re.I,
    )
    return m.group(1).strip() if m else ""


def _extract_input(html: str, name: str) -> str:
    m = re.search(
        r"<input[^>]*name=['\"]%s['\"][^>]*value=['\"]([^'\"]*)['\"]" % re.escape(name),
        html,
        re.I,
    )
    return m.group(1).strip() if m else ""


class Panel:
    """Minimal session wrapper around the panel's ?c=..&a=.. routes."""

    def __init__(self, url: str, username: str, password: str, timeout: int = 30):
        self.base = normalize_base(url)
        self.username = username
        self.password = password
        self.timeout = timeout
        self._jar = http.cookiejar.CookieJar()
        self._ctx = ssl._create_unverified_context()
        self._opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self._jar),
            urllib.request.HTTPSHandler(context=self._ctx),
        )
        self._logged_in = False

    # ------------------------------------------------------------------ core

    def _request(self, query: str, data: dict | None = None) -> tuple[str, int]:
        url = f"{self.base}?{query}"
        body = None
        headers = {"User-Agent": "easypanel-cli/0.1"}
        if data is not None:
            body = urllib.parse.urlencode(data).encode("utf-8")
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        req = urllib.request.Request(url, data=body, headers=headers)
        try:
            with self._opener.open(req, timeout=self.timeout) as resp:
                return resp.read().decode("utf-8", "ignore"), resp.status
        except urllib.error.HTTPError as exc:
            return exc.read().decode("utf-8", "ignore"), exc.code
        except urllib.error.URLError as exc:
            raise PanelError(f"request failed: {exc.reason}") from exc

    def get(self, query: str) -> str:
        self.login()
        return self._request(query)[0]

    def post(self, query: str, data: dict) -> str:
        self.login()
        return self._request(query, data)[0]

    # ----------------------------------------------------------------- login

    def login(self) -> None:
        if self._logged_in:
            return
        html, _ = self._request(
            "c=session&a=login",
            {"username": self.username, "passwd": self.password},
        )
        # A failed login lands on the login form again.
        if "loginForm" in html and "退出登录" not in html:
            raise PanelError("login failed: wrong username or password")
        # Confirm the session by loading the dashboard.
        html, _ = self._request("c=index&a=main")
        if "退出登录" not in html:
            raise PanelError("login failed: session not established")
        self._logged_in = True

    # ------------------------------------------------------------------- ssl

    def ssl_form(self) -> str:
        return self.get("c=ssl&a=sslForm")

    def ssl_current(self) -> dict:
        html = self.ssl_form()
        status = ""
        m = re.search(r"证书状态[：:]\s*([^<\s]+)", html)
        if m:
            status = m.group(1)
        return {
            "status": status,
            "certificate": _extract_textarea(html, "certificate"),
            "certificate_key": _extract_textarea(html, "certificate_key"),
            "http2": "http2" in _extract_input(html, "http2"),
        }

    def ssl_upload(self, certificate: str, private_key: str) -> dict:
        html = self.post(
            "c=ssl&a=ssl",
            {"certificate": certificate, "certificate_key": private_key},
        )
        # The controller renders the form again on success.
        after = self.ssl_current()
        return {"message": _text(html), "after": after}

    def ssl_switch(self, action: str, enabled: bool) -> str:
        """action: sslRewrite | http2 | http3 | hsts (per panel controller)."""
        return self.post(f"c=ssl&a={action}", {"status": "1" if enabled else "0"})

    # ---------------------------------------------------------------- domain

    def domains(self) -> list[dict]:
        html = self.get("c=domain&a=show")
        result = []
        for row in re.findall(r"<tr id='\d+t'>(.*?)</tr>", html, re.S):
            m = re.search(r"domain_del\('([^']+)'", row)
            if not m:
                continue
            name = m.group(1)
            d = re.search(r"<td>([^<]+?)&nbsp;", row)
            result.append({"domain": name, "dir": d.group(1).strip() if d else ""})
        return result

    def domain_add(self, domain: str, subdir: str = "wwwroot", proto: str = "") -> str:
        return self.post(
            "c=domain&a=add",
            {"domain": domain, "subdir": subdir, "proto": proto, "replace": "0"},
        )

    def domain_del(self, domain: str) -> str:
        return self.post("c=domain&a=del", {"domain": domain})

    # ------------------------------------------------------------------ misc

    def restart(self) -> str:
        return self.get("c=index&a=rebootProcess")

    def php_version(self) -> str:
        html = self.get("c=phpset&a=phpset")
        m = re.search(r"<option value=['\"]([^'\"]+)['\"]\s+selected", html)
        return m.group(1) if m else ""

    def php_set(self, version: str) -> str:
        return self.post("c=index&a=phpset&op=change", {"v": version})

    def rewrites(self) -> str:
        return self.get("c=rewrites&a=show")

    def rewrite_add(self, code: str, dst: str = "", host: str = "") -> str:
        return self.post(
            "c=rewrite&a=rewriteAdd",
            {"code": code, "dst": dst, "host": host, "form": "1"},
        )

    def rewrite_del(self, rule_id: str) -> str:
        return self.post("c=rewrite&a=rewriteDel", {"id": rule_id})

    def ftp_form(self) -> str:
        return self.get("c=index&a=ftpForm")

    def ftp_set(self, enabled: bool, subdir: str = "") -> str:
        return self.post(
            "c=index&a=ftp",
            {"ftp": "1" if enabled else "0", "ftp_subdir": subdir},
        )


def _text(html: str) -> str:
    """Strip tags for a short human-readable message."""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()[:300]
