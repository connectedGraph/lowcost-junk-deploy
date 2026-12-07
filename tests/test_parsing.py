"""Offline tests for the parsers (no network, no credentials)."""

import pathlib
import sys
import unittest

ROOT = str(pathlib.Path(__file__).resolve().parent.parent)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from easypanel_cli.panel import Panel, normalize_base, _extract_textarea


LOGIN_OK = "<html><a>退出登录</a><title>主机控制台</title></html>"
DOMAIN_HTML = """
<table>
<tr id='0t'><td>[<a href="javascript:domain_del('xn--i2r.example.com',0)">删除</a>]</td>
<td><a href='http://xn--i2r.example.com'>xn--i2r.example.com</a></td>
<td>wwwroot&nbsp;[<a href="javascript:domain_edit('xn--i2r.example.com')">修改</a>]</td></tr>
<tr id='1t'><td>[<a href="javascript:domain_del('blog.example.com',1)">删除</a>]</td>
<td><a href='http://blog.example.com'>blog.example.com</a></td>
<td>wwwroot/blog&nbsp;[<a href="javascript:domain_edit('blog.example.com')">修改</a>]</td></tr>
</table>
"""


class NormalizeTest(unittest.TestCase):
    def test_forms(self):
        self.assertEqual(normalize_base("https://h:4412"), "https://h:4412/vhost/index.php")
        self.assertEqual(normalize_base("https://h:4412/vhost"), "https://h:4412/vhost/index.php")
        self.assertEqual(
            normalize_base("https://h:4412/vhost/index.php"),
            "https://h:4412/vhost/index.php",
        )


class ExtractTest(unittest.TestCase):
    def test_textarea(self):
        html = "<textarea name='certificate'>PEM</textarea>"
        self.assertEqual(_extract_textarea(html, "certificate"), "PEM")

    def test_domains(self):
        # Patch only the HTTP layer; the parser is what we are testing.
        p = Panel("https://h/vhost/index.php", "u", "p")
        p._logged_in = True
        p._request = lambda query, data=None: (DOMAIN_HTML, 200)  # type: ignore
        rows = p.domains()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["domain"], "xn--i2r.example.com")
        self.assertEqual(rows[1]["dir"], "wwwroot/blog")


if __name__ == "__main__":
    unittest.main()
