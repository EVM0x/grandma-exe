# 🧶 GRANDMA.EXE — the Sweater-O-Matic 3000

An ugly-sweater agent that lives on a **Fly.io Sprite** and knits you a personalised,
genuinely cursed holiday sweater.

Built for **Fly.io Hack-mas 2026** (Ugliest Sweater Award).

**Live:** https://ugly-sweater-caobp.sprites.app

## What it does

You tell GRANDMA.EXE who the victim is and what vibe they're radiating. She:

1. Calls an LLM **through a Sprites connector** (`custom_api` → "KnitGPT", an
   OpenAI-compatible gateway). The API key lives in the Fly org; it never enters
   the Sprite — the Sprite only knows the `sprite.internal` gateway URL.
2. Gets back a design: a sweater name, a cursed motto, a clashing 5-colour
   palette, 3 motifs (skull, duck, mushroom, reindeer…), a pattern style and a
   grandma verdict.
3. Knits it: a pixel-by-pixel SVG sweater is rendered stitch by stitch from the
   palette + motif bitmaps, with the motto across the chest.
4. Saves it to the **Hall of Knits** (persisted on the Sprite's disk, which
   survives sleep) and serves it at `/sweater/<id>.svg`.

If the connector/LLM is unreachable it falls back to hand-knitted (procedural)
designs so grandma never leaves you cold.

## The interface

Deliberately, gloriously tacky: Comic Sans, a scrolling marquee, a hue-rotating
wiggling title, falling snow, blinking NEW! badges, a visitor counter, a
WebAudio jingle-bells button, rainbow diagonal stripes sliding across the page,
sparkle cursor. Ugly is the product.

## Files

| file | what |
| --- | --- |
| `app/sweater.py` | stdlib HTTP server, connector LLM call, SVG knit engine, disk gallery |
| `app/index.html` | the tacky front end |

No third-party Python packages. Python 3.14 on the Sprite, stdlib only.

## Running it on a Sprite

```bash
fly sprites create ugly-sweater --skip-console
fly sprites config update ugly-sweater --org <org> --url-auth public
# connector: dashboard → Sprites → Connectors → Custom API (auth header Bearer)
#   base URL = an OpenAI-compatible endpoint, test URL = <base>/models
fly sprites file push -s ugly-sweater app/sweater.py app/index.html ugly-sweater:/home/sprite/grandma/
fly sprites services register -s ugly-sweater http --port 8080 --restart always \
  --cwd /home/sprite/grandma -- python3 /home/sprite/grandma/sweater.py
```

Override the gateway/model with `KNITGPT_GATEWAY` / `KNITGPT_MODEL` env vars.

## API

- `POST /api/knit` — `{"name": "...", "vibe": "..."}` → JSON design + `svg_url`
- `GET /api/knit?name=...&vibe=...` — same over GET
- `GET /api/gallery` — recent knits
- `GET /sweater/<id>.svg` — the sweater
- `GET /healthz` — `ok`
