# Horological Gear Builder

Fusion 360 add-in that parametrically generates NIHS/CNC-style horological
wheels and pinions, **calibrated against the hand-built reference in the
Fusion document "Horological Gears Automation v2"**.

- Add-in: [`HorologicalGears/`](HorologicalGears/) — see
  [its README](HorologicalGears/README.md) for the tooth geometry, the
  measured reference values, and the dialog reference.
- Command in Fusion: **SOLID → Create → "Horological Wheel / Pinion"**

Status: **installed and verified.** The generated wheel and pinion match
the reference exactly — 403 / 108 faces, identical face areas to 6 decimal
places, identical volumes (3.563688 mm³ / 0.592819 mm³).

> Naming: v1 was called "Cycloidal Gear (Horology)". That was wrong — the
> tooth form is not a cycloid but a circular-arc approximation (ogive arc
> on the wheel, tangency-derived arc on the pinion). Renamed in v2.0.
> The folder `HorologicalGears/` replaces `CycloidalGearHorology/`.

## Layout

```
HorologicalGears/
  HorologicalGears.manifest    add-in manifest (valid GUID, runOnStartup)
  HorologicalGears.py          run()/stop() entry point
  commands/GearCommand/entry.py   dialog, inputs, live preview
  lib/gear_math.py             pure geometry + the measured relationships
  lib/gear_builder.py          Fusion API construction
  resources/make_icons.py      regenerates the icon set from the render
  resources/icons/             18 icon files (1x + @2x, dark, disabled)
  last_error.log               written if a handler throws
```

`lib/gear_math.py` has no Fusion imports, so the relationships can be
read and tested with plain `python3`.

## Fusion MCP bridge

This project is set up so a Claude Code session can inspect and drive the
live Fusion session — that is how the add-in was calibrated against the
real example rather than guessed from the poster.

### In Fusion (one-time)

1. **Preferences → General → API**
2. Enable **"Fusion MCP Server"**.
3. **Read the port from the URL underneath the checkbox**, e.g.
   `http://127.0.0.1:27183/mcp` — *not* the number in the spinner box.
   See the port gotcha below, then fix the port so it stops moving.

### In this project

[`.mcp.json`](.mcp.json) holds the client config:

```json
{
  "mcpServers": {
    "fusion360": {
      "type": "http",
      "url": "http://127.0.0.1:27183/mcp"
    }
  }
}
```

Claude Code reads `.mcp.json` at **session start**, so enabling the server
mid-conversation won't be picked up — start a new session.

### ⚠ The port gotcha that cost us a session

The original config pointed at `http://127.0.0.1:27182`, which failed with
`ECONNRESET`. Two separate causes:

1. **The URL needs the `/mcp` path.** `http://127.0.0.1:PORT` alone is not
   the endpoint.
2. **Port 27182 was occupied by MathWorks/MATLAB**, which accepted the TCP
   connection and immediately dropped it — producing a confusing
   "connection reset" rather than "refused". Fusion wanted its default
   27182, couldn't bind it, and **silently fell back to a random ephemeral
   port**. That is why the spinner box read `27182` while the URL hint
   underneath read `59107`, then `59903`, then `61619` across restarts —
   a different random port every single launch.

So: **trust the URL hint, not the spinner**, and re-check it after every
Fusion restart. To diagnose:

```sh
# what is Fusion actually listening on?
lsof -nP -iTCP -sTCP:LISTEN | grep -i autodesk

# who owns the port you expected?
lsof -nP -iTCP:27182 -sTCP:LISTEN

# does the endpoint answer?
curl -s -X POST http://127.0.0.1:27183/mcp \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"probe","version":"1.0"}}}'
```

**Fix this once and it stops recurring.** In *Preferences → General →
API*, set **Fusion MCP Server Port** to a port MATLAB does not squat —
`27183`, `27200` and `27210` were all free here — then restart Fusion and
set `.mcp.json` to the same value with the `/mcp` path. Fusion only falls
back to a random ephemeral port when it cannot bind the one you asked for,
so once the configured port is actually free, the URL hint will match the
spinner and stay put.

The server exposes four tools: `fusion_mcp_read` (documents, API docs,
screenshots), `fusion_mcp_execute` (run a Python script in the live
design — the workhorse for inspection), `fusion_mcp_update` (undo/redo),
and `fusion_mcp_electronics_read`.

Note that reading `FilletFeature.edges`, `CircularPatternFeature.inputEntities`
and `CombineFeature.targetBody` after the fact fails with
`"Didn't roll editing feature back"`; fillet **radii**, extrude
**extents** and the finished **B-Rep faces** all read fine, and the B-Rep
is the authoritative record anyway.

Sources: [Introducing the Fusion MCP](https://www.autodesk.com/products/fusion-360/blog/introducing-the-fusion-mcp-opening-fusion-to-ai-powered-workflows/) ·
[Build Your Own Fusion Add-ins with the Fusion MCP](https://www.autodesk.com/products/fusion-360/blog/build-your-own-fusion-add-ins-with-the-fusion-mcp/) ·
[Autodesk MCP Server Help](https://help.autodesk.com/view/ADSKMCP/ENU/) ·
[Troubleshooting third-party MCP connections](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/Claude-MCP-connector-failing-to-connect-to-Autodesk-Fusion.html)

## Verifying against the reference

`lib/gear_math.py` is plain Python, so the relationships can be checked
without Fusion:

```sh
cd HorologicalGears/lib
python3 -c "
import gear_math as gm, math
p = gm.compute_params(gm.WHEEL, 40, 0.1)
o = gm.tooth_outline(p)
print('pitch/outer/root  ', p['pitch_diameter'], p['outer_diameter'], p['root_diameter'])
print('real outer Ø      ', round(p['effective_outer_diameter'], 5))   # 4.24343
print('ogive centre |r|  ', round(math.hypot(*o['arc_centre_right']), 5))  # 1.96406
p = gm.compute_params(gm.PINION, 12, 0.1)
print('pinion arc R      ', round(p['addendum_arc_radius'], 5))        # 0.08479
"
```

Those numbers are the ones measured off the reference's own faces. To
re-verify the *solids*, build a wheel and pinion in a scratch document and
compare face groups and volumes against the reference — the reference
document itself should always be treated as read-only.
