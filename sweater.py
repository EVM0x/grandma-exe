#!/usr/bin/env python3
"""GRANDMA.EXE — the Sweater-O-Matic 3000.

An ugly-sweater agent that lives on a Fly.io Sprite.
The LLM is reached through a Sprites connector (KnitGPT) so the model key
never enters this machine.
"""
import base64
import hashlib
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse, unquote

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.expanduser("~"), "grandma-sweaters")
GATEWAY = os.environ.get(
    "KNITGPT_GATEWAY",
    "http://sprite.internal/v1/gateway/custom_api/5lbgsOsybjuv_Shbk9UNHA",
)
MODEL = os.environ.get("KNITGPT_MODEL", "infernhub/ali/deepseek-v4.1-flash-1214")
PORT = int(os.environ.get("PORT", "8080"))
VISITOR_FILE = os.path.join(DATA, "visitors.txt")

# ---------------------------------------------------------------- motifs ----

MOTIFS = {
    "snowflake": ["...#...", ".#.#.#.", "..###..", "#######", "..###..", ".#.#.#.", "...#..."],
    "heart": [".......", ".##.##.", "#######", "#######", ".#####.", "..###..", "...#..."],
    "tree": ["...#...", "..###..", ".#####.", "#######", "..###..", "..###..", "..###.."],
    "star": ["...#...", "..###..", "#######", ".#####.", "..###..", ".##.##.", ".#...#."],
    "skull": [".#####.", "#######", "#..#..#", "#######", ".#####.", ".#.#.#.", "......."],
    "bell": ["...##..", "..####.", ".######", "..####.", "..####.", ".######", "...##.."],
    "deer": ["#..#..#", "#..#..#", ".#####.", ".#####.", "..###..", "..###..", "..###.."],
    "duck": ["...##..", "..###..", ".###...", "######.", "######.", ".####..", "..##..."],
    "eye": ["..###..", ".#...#.", "#..#..#", "#.###.#", "#..#..#", ".#...#.", "..###.."],
    "candy": ["##..##.", "##..##.", "##..##.", "##..##.", "##..##.", "##..##.", "##..##."],
    "mushroom": ["..###..", ".#####.", "#######", "..###..", "..###..", "..###..", "......."],
    "flower": ["...#...", ".#.#.#.", "..###..", "##.#.##", "..###..", ".#.#.#.", "...#..."],
}

GAUDY = ["#ff2e63", "#00ffc8", "#ffe600", "#ff7b00", "#8a2be2", "#39ff14", "#ff00ff", "#00b3ff", "#ff4d00", "#ffffff"]


def pick(arr, rng):
    return arr[rng.randrange(len(arr))]


def design_fallback(name, vibe, seed=None):
    rng = random.Random(seed if seed is not None else hashlib.md5((name + vibe + str(time.time())).encode()).hexdigest())
    palette = rng.sample(GAUDY, 5)
    motifs = rng.sample(list(MOTIFS), 3)
    mottos = [
        "HO HO OH NO", "KNIT HAPPENS", "MERRY CHRISHMESS", "DEAL WITH IT, SANTA",
        "100% WOOL 0% TASTE", "GRANDMA'S GOT THIS", "SLEIGH MY NAME",
    ]
    verdicts = [
        "I knitted this in the dark, on purpose. You're welcome, sweetie.",
        "It's so ugly it loops back to beautiful. Wear it to church.",
        "I ran out of yarn and used my feelings instead.",
        "Your mother will cry. That's the point.",
    ]
    return {
        "sweater_name": f"{name.title()}'s {pick(['Cosmic','Rustic','Nuclear','Sacred','Disco','Feral'], rng)} {pick(['Yuletide','Hangover','Confusion','Gala','Fever'], rng)}",
        "motto": pick(mottos, rng),
        "palette": palette,
        "motifs": motifs,
        "style": pick(["fair_isle", "chaos", "stripes"], rng),
        "verdict": pick(verdicts, rng),
        "hours": rng.randrange(3, 400),
        "engine": "hand-knitted (offline)",
    }


# --------------------------------------------------------------- LLM call ----

SYSTEM = """You are GRANDMA.EXE, an unhinged, loving, gloriously tacky knitting grandmother who lives inside a Fly.io Sprite.
You knit the ugliest possible holiday sweater for a person. Answer with ONLY a JSON object, no prose, no markdown:
{"sweater_name": str, "motto": str (<=22 chars, ALL CAPS, funny), "palette": [5 hex colors, as gaudy/clashing as possible],
 "motifs": [3 keys from: snowflake, heart, tree, star, skull, bell, deer, duck, eye, candy, mushroom, flower],
 "style": "fair_isle" | "chaos" | "stripes", "verdict": str (1-2 sentences, grandma voice, teasing), "hours": int}"""


def parse_json_loose(txt):
    """Parse a JSON object out of an LLM reply, tolerating truncation."""
    i = txt.find("{")
    if i < 0:
        return None
    try:
        obj, _ = json.JSONDecoder().raw_decode(txt[i:])
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    s = txt[i:]
    out = {}
    for k in ("sweater_name", "motto", "verdict", "style"):
        m = re.search(r'"%s"\s*:\s*"([^"]*)"' % k, s)
        if m:
            out[k] = m.group(1)
    m = re.search(r'"palette"\s*:\s*\[([^\]]*)', s)
    if m:
        out["palette"] = re.findall(r"#[0-9a-fA-F]{6}", m.group(1))
    m = re.search(r'"motifs"\s*:\s*\[([^\]]*)', s)
    if m:
        out["motifs"] = [x for x in re.findall(r"[a-z_]+", m.group(1)) if x in MOTIFS]
    m = re.search(r'"hours"\s*:\s*(\d+)', s)
    if m:
        out["hours"] = int(m.group(1))
    return out if out else None


def ask_grandma(name, vibe):
    body = json.dumps({
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"Knit a sweater for {name}. Their vibe today: {vibe or 'unspecified chaos'}."},
        ],
        "temperature": 1.1,
        "max_tokens": 1600,
    }).encode()
    req = urllib.request.Request(
        GATEWAY.rstrip("/") + "/chat/completions",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=90) as r:
        raw = r.read().decode("utf-8", "replace")
    raw = raw.split("data: [DONE]")[0]
    msg = json.loads(raw)["choices"][0]["message"]
    txt = msg.get("content") or ""
    d = parse_json_loose(txt)
    if not isinstance(d, dict):
        raise ValueError("no json in reply: " + txt[:200])
    # sanitise
    pal = [c for c in d.get("palette", []) if re.fullmatch(r"#[0-9a-fA-F]{6}", str(c))][:6]
    if len(pal) < 4:
        raise ValueError("bad palette")
    mot = [m for m in d.get("motifs", []) if m in MOTIFS][:3]
    if not mot:
        raise ValueError("bad motifs")
    out = {
        "sweater_name": str(d.get("sweater_name", "Untitled Nightmare"))[:60],
        "motto": re.sub(r"[^A-Z0-9 !?.,'&+-]", "", str(d.get("motto", "KNIT HAPPENS")).upper())[:22] or "KNIT HAPPENS",
        "palette": pal,
        "motifs": mot,
        "style": d.get("style") if d.get("style") in ("fair_isle", "chaos", "stripes") else "fair_isle",
        "verdict": str(d.get("verdict", ""))[:240],
        "hours": int(d.get("hours", 42)) if str(d.get("hours", "42")).isdigit() else 42,
        "engine": "KnitGPT via Sprites connector",
    }
    return out


# ------------------------------------------------------------ SVG sweater ----

W, H, CELL = 38, 44, 9
BX0, BX1, BY0, BY1 = 8, 30, 6, 42   # body
SX1 = 8                             # sleeve width


def build_grid(design):
    pal = design["palette"]
    rng = random.Random(hash(design["sweater_name"] + design["motto"]))
    grid = [[None] * W for _ in range(H)]

    def is_body(x, y):
        return BX0 <= x < BX1 and BY0 <= y < BY1

    def is_sleeve(x, y):
        return ((0 <= x < SX1 or BX1 <= x < W) and 8 <= y < 28)

    def is_neck(x, y):
        return 16 <= x < 22 and 6 <= y < 11

    for y in range(H):
        for x in range(W):
            if (is_body(x, y) or is_sleeve(x, y)) and not is_neck(x, y):
                grid[y][x] = pal[(y // 3) % len(pal)] if design["style"] != "chaos" else pick(pal, rng)

    # stamp motifs in bands
    motifs = design["motifs"]
    bands = [12, 22, 32] if design["style"] != "chaos" else [10, 18, 26, 34]
    for bi, by in enumerate(bands):
        mo = MOTIFS[motifs[bi % len(motifs)]]
        for bx in range(BX0 + 1, BX1 - 7, 9):
            gx, gy = bx, by
            for ry, row in enumerate(mo):
                for rx, ch in enumerate(row):
                    if ch == "#" and gy + ry < H and gx + rx < W and is_body(gx + rx, gy + ry):
                        grid[gy + ry][gx + rx] = pal[(bi + 2) % len(pal)]
    # sleeves: candy stripes
    for y in range(8, 28):
        for x in list(range(0, SX1)) + list(range(BX1, W)):
            if grid[y][x]:
                grid[y][x] = pal[(x + y) % 2] if design["style"] == "chaos" else pal[(y // 3 + 1) % len(pal)]

    # ribbing
    for y in range(BY1 - 3, BY1):
        for x in range(BX0, BX1):
            if grid[y][x]:
                grid[y][x] = pal[0]
    return grid


def sweater_svg(design):
    grid = build_grid(design)
    pal = design["palette"]
    dark = "#1a1a1a"
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W*CELL} {H*CELL}" width="{W*CELL}" height="{H*CELL}">']
    out.append(f'<rect width="100%" height="100%" fill="{dark}"/>')
    for y in range(H):
        for x in range(W):
            c = grid[y][x]
            if c:
                out.append(f'<rect x="{x*CELL}" y="{y*CELL}" width="{CELL}" height="{CELL}" fill="{c}" stroke="{dark}" stroke-width="0.6"/>')
    # chest motto
    out.append(
        '<text x="50%" y="58%" text-anchor="middle" font-family="Comic Sans MS, Chalkboard SE, cursive" '
        f'font-size="21" font-weight="bold" fill="{pal[-1]}" stroke="{dark}" stroke-width="3" '
        f'paint-order="stroke" letter-spacing="0.5">{design["motto"]}</text>'
    )
    out.append("</svg>")
    return "".join(out)


# ------------------------------------------------------------- persistence ---

def save_sweater(design, who, vibe):
    os.makedirs(DATA, exist_ok=True)
    sid = hashlib.sha1(f"{design['sweater_name']}{time.time()}".encode()).hexdigest()[:10]
    rec = {"id": sid, "who": who, "vibe": vibe, "ts": int(time.time()), **design, "svg": sweater_svg(design)}
    with open(os.path.join(DATA, sid + ".json"), "w") as f:
        json.dump(rec, f)
    return rec


def load_gallery(limit=12):
    if not os.path.isdir(DATA):
        return []
    files = sorted((f for f in os.listdir(DATA) if f.endswith(".json")), key=lambda f: -os.path.getmtime(os.path.join(DATA, f)))
    out = []
    for f in files[:limit]:
        try:
            out.append(json.load(open(os.path.join(DATA, f))))
        except Exception:
            pass
    return out


def bump_visitors():
    os.makedirs(DATA, exist_ok=True)
    try:
        n = int(open(VISITOR_FILE).read().strip() or 0) + 1
    except Exception:
        n = 1
    open(VISITOR_FILE, "w").write(str(n))
    return n


# ---------------------------------------------------------------- HTTP ------

class Handler(BaseHTTPRequestHandler):
    server_version = "GrandmaEXE/3000"

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _send(self, code, body, ctype="text/html; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path in ("/", "/index.html"):
            html = open(os.path.join(HERE, "index.html")).read()
            html = html.replace("{{VISITORS}}", str(bump_visitors()))
            return self._send(200, html)
        if u.path == "/healthz":
            return self._send(200, "ok", "text/plain")
        if u.path == "/api/gallery":
            g = load_gallery()
            for r in g:
                r.pop("svg", None)
            return self._send(200, json.dumps(g), "application/json")
        m = re.match(r"^/sweater/([0-9a-f]{10})\.svg$", u.path)
        if m:
            p = os.path.join(DATA, m.group(1) + ".json")
            if os.path.exists(p):
                rec = json.load(open(p))
                return self._send(200, rec["svg"], "image/svg+xml")
        if u.path == "/api/knit":
            qs = parse_qs(u.query)
            return self.knit(qs.get("name", ["friend"])[0], qs.get("vibe", [""])[0])
        self._send(404, "404 — grandma ate this page")

    def do_POST(self):
        u = urlparse(self.path)
        n = int(self.headers.get("Content-Length", "0") or 0)
        raw = self.rfile.read(n)[:20000]
        if u.path == "/api/knit":
            try:
                d = json.loads(raw or b"{}")
            except Exception:
                d = {}
            return self.knit(str(d.get("name", "friend")), str(d.get("vibe", "")))
        self._send(404, "nope")

    def knit(self, name, vibe, seed=None):
        name = (name or "friend").strip()[:48] or "friend"
        vibe = (vibe or "").strip()[:120]
        try:
            design = ask_grandma(name, vibe)
        except Exception as e:
            sys.stderr.write("KnitGPT failed: %r\n" % (e,))
            design = design_fallback(name, vibe, seed)
        rec = save_sweater(design, name, vibe)
        out = {k: v for k, v in rec.items() if k != "svg"}
        out["svg_url"] = f"/sweater/{rec['id']}.svg"
        return self._send(200, json.dumps(out), "application/json")


def main():
    os.makedirs(DATA, exist_ok=True)
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    sys.stderr.write(f"GRANDMA.EXE listening on :{PORT} (gateway {GATEWAY})\n")
    srv.serve_forever()


if __name__ == "__main__":
    main()
