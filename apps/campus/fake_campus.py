#!/usr/bin/env python3
"""Small fake campus.py for testing test_campus.py (happy path + env bugs)."""
import argparse
import hashlib
import html
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import time
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

BUG = os.environ.get("FAKE_CAMPUS_BUG", "")
RENEW = 17400
MAXREAD = 200 * 1024


class BadCert(Exception):
    def __init__(self, fp):
        self.fp = fp


class NoAnswer(Exception):
    pass


class BadResponse(Exception):
    pass


def set_state(path, text):
    tmp = path + ".new"
    with open(tmp, "w") as f:
        f.write(text + "\n")
    os.replace(tmp, path)


def write_log(path, text):
    line = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime()) + " " + text + "\n"
    old = b""
    try:
        with open(path, "rb") as f:
            old = f.read()
    except OSError:
        pass
    data = old + line.encode()
    if BUG != "no_log_limit" and len(data) > 100 * 1024:
        cut = data[len(data) // 2:]
        nl = cut.find(b"\n")
        if nl >= 0:
            cut = cut[nl + 1:]
        data = cut
    with open(path, "w") as f:
        f.write(data.decode("utf-8", "replace"))


def request(method, url, ca, resolve, pin, body=None):
    sp = urlsplit(url)
    host = sp.hostname
    if not host:
        raise NoAnswer()
    port = sp.port or (443 if sp.scheme == "https" else 80)
    path = sp.path or "/"
    if sp.query:
        path += "?" + sp.query
    ip = resolve.get(host, host)
    if pin:
        pin = pin.strip().lower()
    try:
        raw = socket.create_connection((ip, port), timeout=10)
        raw.settimeout(10)
    except OSError:
        raise NoAnswer()
    sock = raw
    try:
        if sp.scheme == "https":
            if BUG == "ignore_cert":
                ctx = ssl._create_unverified_context()
                sock = ctx.wrap_socket(raw, server_hostname=host)
            else:
                ctx = ssl.create_default_context(cafile=ca) if ca else ssl.create_default_context()
                try:
                    sock = ctx.wrap_socket(raw, server_hostname=host)
                except ssl.SSLCertVerificationError:
                    try:
                        raw2 = socket.create_connection((ip, port), timeout=10)
                        raw2.settimeout(10)
                        un = ssl._create_unverified_context()
                        s2 = un.wrap_socket(raw2, server_hostname=host)
                        der = s2.getpeercert(binary_form=True)
                        fp = hashlib.sha256(der).hexdigest()
                        s2.close()
                    except Exception:
                        raise BadCert("0" * 64)
                    if pin and pin == fp:
                        raw3 = socket.create_connection((ip, port), timeout=10)
                        raw3.settimeout(10)
                        sock = un.wrap_socket(raw3, server_hostname=host)
                        der3 = sock.getpeercert(binary_form=True)
                        if hashlib.sha256(der3).hexdigest() != fp:
                            raise BadCert(hashlib.sha256(der3).hexdigest())
                    else:
                        raise BadCert(fp)
        sock.settimeout(10)
        head = "%s %s HTTP/1.1\r\nHost: %s:%d\r\nConnection: close\r\n" % (
            method, path, host, port)
        if body is not None:
            head += "Content-Type: application/x-www-form-urlencoded\r\n"
            head += "Content-Length: %d\r\n" % len(body)
        head += "\r\n"
        data = head.encode("latin1") + (body or b"")
        try:
            sock.sendall(data)
        except OSError:
            raise NoAnswer()
        buf = b""
        truncated = False
        while len(buf) < MAXREAD:
            try:
                chunk = sock.recv(65536)
            except (socket.timeout, TimeoutError):
                raise NoAnswer()
            except OSError:
                raise NoAnswer()
            if not chunk:
                break
            buf += chunk
        if len(buf) >= MAXREAD:
            truncated = True
        if b"\r\n\r\n" not in buf:
            raise BadResponse()
        hb, bb = buf.split(b"\r\n\r\n", 1)
        lines = hb.split(b"\r\n")
        try:
            status = int(lines[0].split(b" ")[1])
        except Exception:
            raise BadResponse()
        headers = {}
        for ln in lines[1:]:
            if b":" in ln:
                k, v = ln.split(b":", 1)
                headers[k.strip().decode("latin1").lower()] = v.strip().decode("latin1")
        return status, headers, bb, truncated
    except (BadCert, NoAnswer, BadResponse):
        raise
    except ssl.SSLCertVerificationError:
        raise BadCert("0" * 64)
    except (socket.timeout, TimeoutError, OSError):
        raise NoAnswer()
    finally:
        try:
            sock.close()
        except Exception:
            pass


def parse_attrs(s):
    out = {}
    for m in re.finditer(
            r'([A-Za-z_:][-A-Za-z0-9_:.]*)\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s>]+))', s):
        val = m.group(2)
        if val is None:
            val = m.group(3)
        if val is None:
            val = m.group(4) or ""
        out[m.group(1).lower()] = html.unescape(val)
    return out


def parse_form(text, page_url):
    fm = re.search(r"<form\b([^>]*)>", text, re.I)
    attrs = parse_attrs(fm.group(1)) if fm else {}
    action = attrs.get("action")
    action = urljoin(page_url, action) if action else urljoin(page_url, "/")
    hidden = {}
    user_field = "username"
    pass_field = "password"
    found_text = False
    for im in re.finditer(r"<input\b([^>]*)>", text, re.I):
        ia = parse_attrs(im.group(1))
        name = ia.get("name")
        if not name:
            continue
        typ = (ia.get("type") or "text").lower()
        if typ == "hidden":
            hidden[name] = ia.get("value", "")
        elif typ == "password":
            pass_field = name
        elif typ == "text":
            user_field = name
            found_text = True
    if not fm:
        hidden = {"4Tredir": "/", "magic": urlsplit(page_url).query}
        action = urljoin(page_url, "/")
    if BUG == "static_fields":
        hidden = {"4Tredir": "/", "magic": urlsplit(page_url).query}
        action = urljoin(page_url, "/")
        user_field = "username"
        pass_field = "password"
    return action, hidden, user_field, pass_field


def extract_login(resp, base):
    status, headers, body, truncated = resp
    loc = headers.get("location")
    if loc:
        return urljoin(base, loc)
    text = body.decode("utf-8", "replace")
    if BUG != "no_window":
        m = re.search(r'window\.location\s*=\s*["\']([^"\']+)["\']', text)
        if m:
            return urljoin(base, m.group(1))
    if BUG != "no_meta":
        for mm in re.finditer(r"<meta\b([^>]*)>", text, re.I):
            ma = parse_attrs(mm.group(1))
            if ma.get("http-equiv", "").lower() == "refresh":
                content = ma.get("content", "")
                um = re.search(r"url\s*=\s*([^\s;]+)", content, re.I)
                if um:
                    return urljoin(base, um.group(1).strip("\"'"))
    return None


def ssid_from(net_cmd):
    try:
        out = subprocess.run(net_cmd, shell=True, capture_output=True, text=True,
                             timeout=10).stdout
    except Exception:
        return ""
    if "wpa_state=" in out:
        lines = out.splitlines()
        st = ""
        sid = ""
        for ln in lines:
            if ln.startswith("wpa_state="):
                st = ln.split("=", 1)[1].strip()
            if ln.startswith("ssid="):
                sid = ln.split("=", 1)[1].strip()
        return sid if st == "COMPLETED" else ""
    return out.strip()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--config", required=True)
    p.add_argument("--state", required=True)
    p.add_argument("--log", required=True)
    p.add_argument("--net", default="wpa_cli -p /var/run/wpa_supplicant -i wlan0 status")
    p.add_argument("--probe", action="append", default=[])
    p.add_argument("--ca", default="")
    p.add_argument("--resolve", action="append", default=[])
    p.add_argument("--once", action="store_true")
    p.add_argument("--scale", type=float, default=1.0)
    a = p.parse_args()
    state = a.state
    scale = a.scale if a.scale else 1.0
    try:
        with open(a.config) as f:
            cfg = json.load(f)
    except Exception:
        cfg = None
    if not isinstance(cfg, dict) or cfg.get("on") is not True:
        set_state(state, "off")
        write_log(a.log, "off")
        return 0
    if ssid_from(a.net) != cfg.get("ssid"):
        set_state(state, "away")
        write_log(a.log, "away")
        return 0
    resolve = {}
    for r in a.resolve:
        if "=" in r:
            h, ip = r.split("=", 1)
            resolve[h.lower()] = ip
    probes = a.probe or ["http://captive.apple.com/",
                         "http://connectivitycheck.gstatic.com/generate_204"]
    login_url = None
    for probe in probes:
        try:
            resp = request("GET", probe, a.ca, resolve, "")
        except BadCert as e:
            set_state(state, "badcert " + e.fp.lower())
            write_log(a.log, "badcert")
            return 0
        except NoAnswer:
            continue
        except BadResponse:
            set_state(state, "unclear")
            write_log(a.log, "unclear")
            return 0
        st, hdrs, body, trunc = resp
        if st == 204 or (st == 200 and b"Success" in body):
            set_state(state, "online")
            write_log(a.log, "online")
            return 0
        if trunc:
            set_state(state, "unclear")
            write_log(a.log, "unclear")
            return 0
        login_url = extract_login(resp, probe)
        if login_url:
            break
        set_state(state, "unclear")
        write_log(a.log, "unclear")
        return 0
    if not login_url:
        set_state(state, "noanswer")
        write_log(a.log, "noanswer")
        return 0
    if BUG != "ignore_host":
        lu = urlsplit(login_url)
        if lu.scheme != "https" or lu.hostname != cfg.get("host"):
            set_state(state, "unclear")
            write_log(a.log, "unsafe login page")
            return 0
    pin = cfg.get("pin") or ""
    try:
        resp = request("GET", login_url, a.ca, resolve, pin)
    except BadCert as e:
        set_state(state, "badcert " + e.fp.lower())
        write_log(a.log, "badcert")
        return 0
    except NoAnswer:
        set_state(state, "noanswer")
        write_log(a.log, "noanswer")
        return 0
    except BadResponse:
        set_state(state, "unclear")
        write_log(a.log, "unclear")
        return 0
    st, hdrs, body, trunc = resp
    if st != 200 or trunc:
        set_state(state, "unclear")
        write_log(a.log, "unclear")
        return 0
    page = body.decode("utf-8", "replace")
    action, hidden, user_field, pass_field = parse_form(page, login_url)
    if BUG != "ignore_host":
        au = urlsplit(action)
        if au.scheme != "https" or au.hostname != cfg.get("host"):
            set_state(state, "unclear")
            write_log(a.log, "unsafe form action")
            return 0
    fields = dict(hidden)
    fields[user_field] = cfg.get("user", "")
    fields[pass_field] = cfg.get("password", "")
    body_out = urlencode(fields).encode()
    try:
        resp = request("POST", action, a.ca, resolve, pin, body=body_out)
    except BadCert as e:
        set_state(state, "badcert " + e.fp.lower())
        write_log(a.log, "badcert")
        return 0
    except NoAnswer:
        set_state(state, "noanswer")
        write_log(a.log, "noanswer")
        return 0
    except BadResponse:
        set_state(state, "unclear")
        write_log(a.log, "unclear")
        return 0
    st, hdrs, body, trunc = resp
    if st != 200 or trunc:
        set_state(state, "unclear")
        write_log(a.log, "unclear")
        return 0
    page = body.decode("utf-8", "replace")
    if "keepalive" in page and "window.location" in page:
        m = re.search(r"/keepalive\?([0-9a-fA-F]+)", page)
        if m:
            tok = m.group(1)
            try:
                fd = os.open(state + ".token", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                os.write(fd, tok.encode())
                os.close(fd)
                os.chmod(state + ".token", 0o600)
            except OSError:
                pass
        set_state(state, "in %d" % int(time.time() + RENEW / scale))
        write_log(a.log, "logged in")
        return 0
    if "failed" in page.lower() or "invalid" in page.lower() or "<form" in page.lower():
        set_state(state, "refused 1")
        write_log(a.log, "login refused")
        return 0
    set_state(state, "unclear")
    write_log(a.log, "unclear")
    return 0


if __name__ == "__main__":
    sys.exit(main())
