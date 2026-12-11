#!/usr/bin/env sh
# Build the polybar + rofi palette from the currently active wallpaper.
# Green and cyan hues are deliberately excluded.
# Usage: wallpaper-theme.sh [wallpaper-path] [--apply-only]
#   --apply-only writes the configs but does not restart polybar (session start).

POLYBAR_DIR="$HOME/.config/polybar"
COLORS_FILE="$POLYBAR_DIR/colors.ini"
PALETTE_FILE="$POLYBAR_DIR/palette.env"
ROFI_COLORS_FILE="$HOME/.config/rofi/themes/colors.rasi"
WALLPAPER=""
APPLY_ONLY=0

if [ "${1:-}" = "--apply-only" ]; then
    APPLY_ONLY=1
elif [ -n "${1:-}" ]; then
    WALLPAPER="$1"
fi
if [ "${2:-}" = "--apply-only" ]; then
    APPLY_ONLY=1
fi

if [ -z "$WALLPAPER" ]; then
    WALLPAPER=$(sed -n "s/.*--bg-[a-z]* *'\([^']*\)'.*/\1/p" "$HOME/.fehbg" 2>/dev/null | head -1)
fi
if [ -z "$WALLPAPER" ]; then
    WALLPAPER="$HOME/Desktop/Wallpapers/Devil-girl.jpg"
fi
[ -f "$WALLPAPER" ] || exit 0

PAL=$(python3 - "$WALLPAPER" <<'PY'
import sys
import colorsys
from collections import Counter
from PIL import Image

path = sys.argv[1]


def hexof(rgb):
    return '#%02X%02X%02X' % tuple(int(max(0, min(1, c)) * 255 + 0.5) for c in rgb)


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def hue_deg(h):
    return (h * 360.0) % 360.0


def is_blocked_hue(deg):
    # green + cyan are intentionally excluded
    return 70 <= deg <= 200


try:
    im = Image.open(path).convert('RGB')
    # Keep aspect but sample enough pixels for stable hue detection.
    im.thumbnail((220, 220))
    pixels = list(im.getdata())
except Exception:
    pixels = []

# Bucket pixels by hue so a coherent accent color beats mixed muddy averages.
buckets = {}
for (r, g, b) in pixels:
    rf, gf, bf = r / 255.0, g / 255.0, b / 255.0
    h, s, v = colorsys.rgb_to_hsv(rf, gf, bf)
    deg = hue_deg(h)
    if is_blocked_hue(deg):
        continue
    # Ignore near-black/near-white/washed pixels that usually belong to background.
    if v < 0.12 or v > 0.985:
        continue
    if s < 0.10:
        continue

    bucket = int(deg // 12) % 30  # 12-degree buckets
    bkt = buckets.setdefault(bucket, {
        'weight': 0.0, 'sat_sum': 0.0, 'val_sum': 0.0,
        'r': 0.0, 'g': 0.0, 'b': 0.0, 'deg': 0.0, 'n': 0,
    })

    # Weight vivid, mid-bright pixels more than dark/gray background pixels.
    vivid = (s ** 1.15)
    mid = 1.0 - min(1.0, abs(v - 0.62) / 0.62)
    w = vivid * (0.35 + 0.65 * mid)
    bkt['weight'] += w
    bkt['sat_sum'] += s * w
    bkt['val_sum'] += v * w
    bkt['r'] += rf * w
    bkt['g'] += gf * w
    bkt['b'] += bf * w
    bkt['deg'] += deg * w
    bkt['n'] += 1

candidates = []
for bkt in buckets.values():
    w = bkt['weight']
    if w <= 0 or bkt['n'] < 8:
        continue
    rgb = (bkt['r'] / w, bkt['g'] / w, bkt['b'] / w)
    avg_s = bkt['sat_sum'] / w
    avg_v = bkt['val_sum'] / w
    avg_deg = bkt['deg'] / w
    # Prefer coherent vivid hues, but still allow a dominant less-saturated hue.
    score = w * (0.45 + avg_s) * (0.70 + 0.30 * (1.0 - abs(avg_v - 0.60)))
    candidates.append((score, avg_deg, rgb, avg_s, avg_v))

candidates.sort(reverse=True)

# If no colorful bucket survived, fall back to overall average but keep hue sane.
if not candidates:
    r = g = b = n = 0.0
    for (rr, gg, bb) in pixels:
        rf, gf, bf = rr / 255.0, gg / 255.0, bb / 255.0
        h, s, v = colorsys.rgb_to_hsv(rf, gf, bf)
        deg = hue_deg(h)
        if is_blocked_hue(deg) or v < 0.08:
            continue
        w = 0.2 + s
        r += rf * w; g += gf * w; b += bf * w; n += w
    if n > 0:
        base = (r / n, g / n, b / n)
        bh, bs, bv = colorsys.rgb_to_hsv(*base)
        candidates = [(1.0, hue_deg(bh), base, bs, bv)]
    else:
        candidates = [(1.0, 345.0, (0.88, 0.34, 0.48), 0.72, 0.82)]

# Pick best candidate; prefer stronger saturation when scores are close.
best = candidates[0]
if len(candidates) > 1:
    top_score = candidates[0][0]
    close = [c for c in candidates[:6] if c[0] >= top_score * 0.72]
    # among close, prefer higher saturation, then score
    close.sort(key=lambda c: (c[3], c[0]), reverse=True)
    best = close[0]

_score, _deg, base, base_s, base_v = best
h, s, v = colorsys.rgb_to_hsv(*base)

# Normalize for UI readability (clear accent, not muddy/dark).
accent_s = clamp(max(s, base_s, 0.58), 0.58, 0.96)
accent_v = clamp(max(v, 0.74), 0.74, 0.95)
occupied_s = clamp(accent_s * 0.40, 0.20, 0.44)
occupied_v = clamp(accent_v + 0.10, 0.86, 1.00)
dim_s = clamp(accent_s * 0.20, 0.08, 0.24)
dim_v = clamp(accent_v * 0.58, 0.40, 0.62)


def variant(target_v, target_s):
    return hexof(colorsys.hsv_to_rgb(h, clamp(target_s, 0, 1), clamp(target_v, 0, 1)))


accent = variant(accent_v, accent_s)
occupied = variant(occupied_v, occupied_s)
dim = variant(dim_v, dim_s)

# Urgent: prefer a warm/red candidate from wallpaper; else use readable red/magenta.
warm = [c for c in candidates if (c[1] >= 315 or c[1] <= 35) and c[3] >= 0.18]
if warm:
    wc = warm[0]
    wh, ws, wv = colorsys.rgb_to_hsv(*wc[2])
    urgent = hexof(colorsys.hsv_to_rgb(wh, clamp(max(ws, 0.68), 0.62, 0.92), clamp(max(wv, 0.80), 0.74, 0.94)))
else:
    # Keep red-ish urgent when accent is far from red; still coherent.
    urgent_h = h if (hue_deg(h) >= 315 or hue_deg(h) <= 35) else 0.0
    urgent = hexof(colorsys.hsv_to_rgb(urgent_h, 0.80, 0.88))

print('ACCENT=%s' % accent)
print('OCCUPIED=%s' % occupied)
print('DIM=%s' % dim)
print('URGENT=%s' % urgent)
PY
)

ACCENT=$(printf '%s\n' "$PAL" | sed -n 's/^ACCENT=//p')
OCCUPIED=$(printf '%s\n' "$PAL" | sed -n 's/^OCCUPIED=//p')
DIM=$(printf '%s\n' "$PAL" | sed -n 's/^DIM=//p')
URGENT=$(printf '%s\n' "$PAL" | sed -n 's/^URGENT=//p')

# Never write an empty palette: keep the previous one if extraction failed.
if [ -z "$ACCENT" ] || [ -z "$OCCUPIED" ] || [ -z "$DIM" ] || [ -z "$URGENT" ]; then
    exit 0
fi

ROFI_COLORS=$(printf '/* Generated from wallpaper palette by wallpaper-theme.sh */\n* {\n    background:     #0A0E0F;\n    background-alt: #141A1C;\n    foreground:     #E6E6E6;\n    selected:       %s;\n    highlight:      %s;\n    urgent:         %s;\n    on:             %s;\n    off:            %s;\n    dim:            %s;\n}\n' \
    "$ACCENT" "$OCCUPIED" "$URGENT" "$OCCUPIED" "$URGENT" "$DIM")
mkdir -p "$(dirname "$ROFI_COLORS_FILE")"
OLD_ROFI=""
[ -f "$ROFI_COLORS_FILE" ] && OLD_ROFI=$(cat "$ROFI_COLORS_FILE")
if [ "$ROFI_COLORS" != "$OLD_ROFI" ]; then
    printf '%s\n' "$ROFI_COLORS" > "$ROFI_COLORS_FILE"
fi

NEW_PALETTE=$(printf 'ACCENT=%s\nOCCUPIED=%s\nDIM=%s\nURGENT=%s\n' \
    "$ACCENT" "$OCCUPIED" "$DIM" "$URGENT")
OLD_PALETTE=""
if [ -f "$PALETTE_FILE" ]; then
    OLD_PALETTE=$(cat "$PALETTE_FILE")
fi
# Idempotent: no file writes and no bar restart when nothing changed.
if [ "$NEW_PALETTE" = "$OLD_PALETTE" ]; then
    exit 0
fi

printf '%s\n' "$NEW_PALETTE" > "$PALETTE_FILE"

if [ -f "$COLORS_FILE" ]; then
    python3 - "$COLORS_FILE" "$ACCENT" "$OCCUPIED" "$DIM" "$URGENT" <<'PY'
import re
import sys

path = sys.argv[1]
values = {
    'fg': sys.argv[2],
    'ac': sys.argv[2],
    'ghost': sys.argv[3],
    'muted': sys.argv[4],
    'red': sys.argv[5],
}
with open(path) as fh:
    lines = fh.read().splitlines()
out = []
for line in lines:
    match = re.match(r'^([A-Za-z0-9_-]+)(\s*=\s*)(.*)$', line)
    if match and match.group(1) in values:
        out.append(match.group(1) + match.group(2) + values[match.group(1)])
    else:
        out.append(line)
with open(path, 'w') as fh:
    fh.write('\n'.join(out) + '\n')
PY
fi

# Keep window borders in sync with the same palette.
if command -v bspc >/dev/null 2>&1; then
    bspc config focused_border_color "$ACCENT" 2>/dev/null || true
    bspc config active_border_color "$DIM" 2>/dev/null || true
    bspc config normal_border_color "$DIM" 2>/dev/null || true
fi

if [ "$APPLY_ONLY" -eq 0 ] && [ -x "$POLYBAR_DIR/Bar.sh" ]; then
    "$POLYBAR_DIR/Bar.sh" >/dev/null 2>&1 &
fi
