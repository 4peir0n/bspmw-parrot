#!/usr/bin/env python3
"""Pentest-lab launcher/gallery for bspwm (GTK3).

- Hover highlights items without moving selection/scroll.
- Click or Enter activates selection.
- Arrow keys navigate; Tab cycles modes; Esc closes.
- Modes: Apps, Run, Windows, SSH, Wallpapers (gallery).
"""
import configparser
import glob
import hashlib
import html
import os
import shlex
import subprocess
import sys
import threading
from pathlib import Path

import math

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Pango", "1.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango  # noqa: E402
import cairo

HOME = Path.home()
PALETTE_FILE = HOME / ".config/polybar/palette.env"
WALL_DIR = HOME / "Desktop/Wallpapers"
THEME_SCRIPT = HOME / ".config/polybar/wallpaper-theme.sh"
TERMINAL = os.environ.get("TERMINAL", "kitty")
ICON_THEME = None
THUMB_DIR = HOME / ".cache/launcher-ui/thumbs"
APP_CACHE = {"apps": None}


def get_icon_theme():
    global ICON_THEME
    if ICON_THEME is None:
        ICON_THEME = Gtk.IconTheme.get_default()
    return ICON_THEME

DEFAULTS = {
    "ACCENT": "#E0284E",
    "OCCUPIED": "#FF99AE",
    "DIM": "#8C7378",
    "URGENT": "#D93052",
    "BG": "#0A0E0F",
    "BG_ALT": "#141A1C",
    "FG": "#E6E6E6",
}


def read_palette():
    p = DEFAULTS.copy()
    try:
        for line in PALETTE_FILE.read_text().splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip()
                if k in p and v:
                    p[k] = v
    except Exception:
        pass
    return p


def css_for_palette(p):
    # Hover uses CSS :hover only (visual). Selection uses .selected class.
    return f"""
    * {{
        font-family: "Iosevka Nerd Font", "Iosevka", monospace;
    }}
    window {{
        background-color: transparent;
        color: {p['FG']};
        border: none;
        border-radius: 1px;
    }}
    .root {{
        padding: 22px;
    }}
    .search {{
        background: {p['BG_ALT']};
        color: {p['FG']};
        border: 2px solid {p['ACCENT']};
        border-radius: 12px;
        padding: 10px 14px;
        font-size: 12px;
        min-height: 18px;
        caret-color: {p['ACCENT']};
        box-shadow: none;
    }}
    .search:focus {{
        border-color: {p['OCCUPIED']};
        box-shadow: none;
    }}
    .modebar {{
        margin-top: 4px;
    }}
    .mode-btn {{
        background: {p['BG_ALT']};
        color: {p['DIM']};
        border: none;
        border-radius: 10px;
        padding: 10px 10px;
        font-size: 11px;
        font-weight: 600;
        box-shadow: none;
        min-height: 0;
    }}
    .mode-btn:hover {{
        background: #1c2426;
        color: {p['FG']};
    }}
    .mode-btn.active {{
        background: {p['ACCENT']};
        color: {p['BG']};
    }}
    .hint {{
        color: {p['DIM']};
        font-size: 9px;
        margin-top: 0px;
    }}
    scrolledwindow, viewport {{
        background-color: transparent;
        border: none;
    }}
    scrollbar slider {{
        background-color: {p['ACCENT']};
        border-radius: 8px;
        min-width: 6px;
        min-height: 24px;
    }}
    scrollbar trough {{
        background-color: {p['BG_ALT']};
        border-radius: 8px;
    }}
    flowbox {{
        padding: 2px;
        background-color: transparent;
    }}
    flowboxchild {{
        padding: 0;
        margin: 0;
        outline: none;
        background-color: transparent;
    }}
    .item-eb {{
        background-color: transparent;
    }}
    .item {{
        background-color: transparent;
        border: 2px solid transparent;
        border-radius: 10px;
        padding: 8px 10px;
        margin: 2px;
    }}
    .item.hover {{
        background-color: #202a2c;
        border-color: {p['DIM']};
    }}
    /* selected is controlled by app state, not by hover */
    flowboxchild:selected .item, .item.selected {{
        background-color: {p['ACCENT']};
        border-color: {p['OCCUPIED']};
        color: {p['BG']};
    }}
    .item.selected.hover {{
        background-color: {p['ACCENT']};
        border-color: {p['OCCUPIED']};
    }}
    flowboxchild:selected .item label, .item.selected label,
    .item.selected.hover label {{
        color: {p['BG']};
    }}
    .item-label {{
        color: {p['FG']};
        font-size: 11px;
    }}
    .item-sub {{
        color: {p['DIM']};
        font-size: 9px;
    }}
    .item.selected .item-sub,
    .item.selected.hover .item-sub {{
        color: {p['BG']};
        opacity: 0.88;
    }}
    .wall-item {{
        background-color: {p['BG_ALT']};
        border: 2px solid {p['BG_ALT']};
        border-radius: 12px;
        padding: 6px;
        margin: 3px;
    }}
    .wall-item .item-label {{
        font-size: 9px;
        color: {p['DIM']};
    }}
    .wall-item.hover {{
        border-color: {p['DIM']};
        background-color: #1d2729;
    }}
    .wall-item.hover .item-label {{
        color: {p['FG']};
    }}
    flowboxchild:selected .wall-item, .wall-item.selected {{
        background-color: #1b2325;
        border-color: {p['ACCENT']};
    }}
    .wall-item.selected.hover {{
        background-color: #1b2325;
        border-color: {p['OCCUPIED']};
    }}
    flowboxchild:selected .wall-item label, .wall-item.selected label,
    .wall-item.selected.hover label {{
        color: {p['FG']};
    }}
    .wall-item.selected .item-label {{
        color: {p['OCCUPIED']};
    }}
    """.encode("utf-8")


class Item:
    def __init__(self, title, subtitle="", icon_name=None, pixbuf=None, action=None, kind="app", search_text=None):
        self.title = title
        self.subtitle = subtitle
        self.icon_name = icon_name
        self.pixbuf = pixbuf
        self.action = action or (lambda: None)
        self.kind = kind
        self.search_text = (search_text or f"{title} {subtitle}").lower()


def _thumb_cache_path(src, size):
    src = Path(src)
    try:
        st = src.stat()
        key = f"{src}|{st.st_size}|{int(st.st_mtime)}|{size}"
    except Exception:
        key = f"{src}|{size}"
    name = hashlib.sha1(key.encode()).hexdigest() + ".png"
    return THUMB_DIR / name


def round_pixbuf(pb, radius=10):
    if pb is None:
        return None
    w, h = pb.get_width(), pb.get_height()
    if w <= 0 or h <= 0:
        return pb
    radius = max(0, min(radius, min(w, h) // 2))
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surface)
    cr.new_sub_path()
    cr.arc(w - radius, radius, radius, -math.pi / 2, 0)
    cr.arc(w - radius, h - radius, radius, 0, math.pi / 2)
    cr.arc(radius, h - radius, radius, math.pi / 2, math.pi)
    cr.arc(radius, radius, radius, math.pi, 3 * math.pi / 2)
    cr.close_path()
    cr.clip()
    Gdk.cairo_set_source_pixbuf(cr, pb, 0, 0)
    cr.paint()
    rounded = Gdk.pixbuf_get_from_surface(surface, 0, 0, w, h)
    return rounded or pb


def _load_pixbuf_file(path):
    try:
        return GdkPixbuf.Pixbuf.new_from_file(path)
    except Exception:
        return None


def _load_pixbuf_scaled(path, w, h, preserve=True):
    try:
        return GdkPixbuf.Pixbuf.new_from_file_at_scale(path, w, h, preserve)
    except Exception:
        return None


def load_pixbuf(path, size, cover=False, radius=0):
    path = str(path)
    # size can be int (square) or (w,h)
    if isinstance(size, (tuple, list)):
        tw, th = int(size[0]), int(size[1])
    else:
        tw = th = int(size)

    cache_key = f"{tw}x{th}|r{radius}|{'cover' if cover else 'fit'}"
    try:
        THUMB_DIR.mkdir(parents=True, exist_ok=True)
        cache = _thumb_cache_path(path, cache_key)
        if cache.exists():
            pb = GdkPixbuf.Pixbuf.new_from_file(str(cache))
            if pb is not None:
                return pb
    except Exception:
        cache = None

    pb = None
    if cover:
        scale_size = max(tw, th)
        pb = _load_pixbuf_scaled(path, scale_size, scale_size, True)
        if pb is None:
            pb = _load_pixbuf_file(path)
    else:
        pb = _load_pixbuf_scaled(path, tw, th, True)
        if pb is None:
            pb = _load_pixbuf_file(path)

    # Fallback for formats GdkPixbuf can't read (e.g. webp on some systems): use ImageMagick.
    if pb is None and cache is not None:
        try:
            cmd = ["convert", path, "-auto-orient", "-thumbnail", f"{max(tw,th)*2}x{max(tw,th)*2}^",
                   "-gravity", "center", "-extent", f"{tw}x{th}", str(cache)] if cover else \
                  ["convert", path, "-auto-orient", "-thumbnail", f"{tw}x{th}", str(cache)]
            r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8)
            if r.returncode == 0 and cache.exists():
                pb = GdkPixbuf.Pixbuf.new_from_file(str(cache))
        except Exception:
            pb = None
    if pb is None:
        return None
    if cover:
        w, h = pb.get_width(), pb.get_height()
        if w <= 0 or h <= 0:
            return pb
        scale = max(tw / w, th / h)
        nw, nh = max(1, int(w * scale)), max(1, int(h * scale))
        pb = pb.scale_simple(nw, nh, GdkPixbuf.InterpType.BILINEAR)
        w, h = pb.get_width(), pb.get_height()
        x = max(0, (w - tw) // 2)
        y = max(0, (h - th) // 2)
        pw = min(tw, w - x)
        ph = min(th, h - y)
        pb = pb.new_subpixbuf(x, y, pw, ph)
    if radius and pb is not None:
        pb = round_pixbuf(pb, radius=radius)

    try:
        if cache is not None:
            tmp = str(cache) + ".tmp"
            pb.savev(tmp, "png", [], [])
            os.replace(tmp, str(cache))
    except Exception:
        pass
    return pb


def load_icon_pixbuf(icon_name, size):
    if not icon_name:
        return None
    icon_name = str(icon_name).strip()
    if not icon_name:
        return None
    # Some .desktop icons are absolute paths.
    if icon_name.startswith("/") and os.path.exists(icon_name):
        return load_pixbuf(icon_name, size)

    theme = get_icon_theme()
    # strip extension if provided
    if "." in icon_name and "/" not in icon_name:
        base = icon_name.rsplit(".", 1)[0]
        try:
            if theme.has_icon(base):
                icon_name = base
        except Exception:
            pass
    try:
        return theme.load_icon(icon_name, size, 0)
    except Exception:
        # try common fallbacks
        for alt in ("application-x-executable", "utilities-terminal", "image-x-generic"):
            try:
                return theme.load_icon(alt, size, 0)
            except Exception:
                continue
    return None


def desktop_entries():
    cached = APP_CACHE.get("apps")
    if cached is not None:
        return list(cached)
    seen = set()
    items = []
    dirs = [
        HOME / ".local/share/applications",
        Path("/usr/share/applications"),
        Path("/usr/local/share/applications"),
    ]
    for d in dirs:
        if not d.exists():
            continue
        for path in sorted(d.glob("*.desktop")):
            cp = configparser.ConfigParser(interpolation=None)
            try:
                cp.read(path, encoding="utf-8")
            except Exception:
                continue
            if "Desktop Entry" not in cp:
                continue
            de = cp["Desktop Entry"]
            if de.get("Type", "Application") != "Application":
                continue
            if de.get("NoDisplay", "false").lower() == "true":
                continue
            if de.get("Hidden", "false").lower() == "true":
                continue
            name = de.get("Name", "").strip()
            if not name:
                continue
            exec_cmd = de.get("Exec", "").strip()
            if not exec_cmd:
                continue
            key = (name.lower(), exec_cmd)
            if key in seen:
                continue
            seen.add(key)
            icon = de.get("Icon", "").strip() or "application-x-executable"
            comment = de.get("Comment", "").strip() or de.get("GenericName", "").strip()
            term = de.get("Terminal", "false").lower() == "true"
            items.append(Item(
                title=name,
                subtitle=comment,
                icon_name=icon,
                action=lambda c=exec_cmd, t=term, n=name: launch_desktop(c, t, n),
                kind="app",
                search_text=f"{name} {comment} {exec_cmd} {icon}",
            ))
    items.sort(key=lambda i: i.title.lower())
    APP_CACHE["apps"] = items
    return list(items)


def clean_exec(exec_cmd):
    # Remove desktop field codes like %f %U etc.
    parts = []
    for tok in shlex.split(exec_cmd):
        if "%" in tok and len(tok) <= 3:
            continue
        parts.append(tok)
    return parts


def launch_desktop(exec_cmd, terminal=False, title=""):
    argv = clean_exec(exec_cmd)
    if not argv:
        return
    if terminal:
        argv = [TERMINAL, "-e", *argv]
    subprocess.Popen(argv, cwd=str(HOME), start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def run_command(cmd):
    cmd = cmd.strip()
    if not cmd:
        return
    subprocess.Popen(["bash", "-lc", cmd], cwd=str(HOME), start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def load_windows():
    items = []
    try:
        out = subprocess.check_output(["wmctrl", "-l", "-x"], text=True, stderr=subprocess.DEVNULL)
    except Exception:
        return [Item("wmctrl not available", "Install wmctrl to list windows", icon_name="dialog-warning", kind="info")]
    for line in out.splitlines():
        parts = line.split(None, 3)
        if len(parts) < 4:
            continue
        wid, desk, wmclass, title = parts
        title = title.strip() or wmclass
        items.append(Item(
            title=title,
            subtitle=f"desktop {desk} · {wmclass}",
            icon_name=wmclass.split(".")[-1].lower() if "." in wmclass else wmclass.lower(),
            action=lambda w=wid: (subprocess.Popen(["wmctrl", "-i", "-a", w],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL), None)[1],
            kind="window",
            search_text=f"{title} {wmclass} {desk} {wid}",
        ))
    if not items:
        items.append(Item("No windows", "No open windows found", icon_name="window", kind="info"))
    return items


def load_ssh_hosts():
    hosts = []
    seen = set()
    cfg = HOME / ".ssh/config"
    if cfg.exists():
        try:
            for line in cfg.read_text().splitlines():
                line = line.strip()
                if line.lower().startswith("host "):
                    for h in line.split()[1:]:
                        if "*" in h or "?" in h or h in seen:
                            continue
                        seen.add(h)
                        hosts.append(h)
        except Exception:
            pass
    known = HOME / ".ssh/known_hosts"
    if known.exists():
        try:
            for line in known.read_text().splitlines():
                if not line or line.startswith("#"):
                    continue
                token = line.split()[0]
                for h in token.split(","):
                    h = h.strip().strip("[]")
                    if ":" in h and h.count(":") == 1:
                        h = h.split(":")[0]
                    if not h or h in seen or " " in h:
                        continue
                    seen.add(h)
                    hosts.append(h)
        except Exception:
            pass
    items = []
    for h in hosts:
        items.append(Item(
            title=h,
            subtitle="Open SSH session in kitty",
            icon_name="network-server",
            action=lambda host=h: run_command(f"{shlex.quote(TERMINAL)} -e ssh {shlex.quote(host)}"),
            kind="ssh",
            search_text=f"{h} ssh",
        ))
    if not items:
        items.append(Item("No SSH hosts", "Type a host and press Enter (user@host)", icon_name="network-server", kind="info"))
    return items


def load_wallpapers():
    exts = ("*.jpg", "*.jpeg", "*.png", "*.webp")
    files = []
    if WALL_DIR.exists():
        for ext in exts:
            files.extend(WALL_DIR.glob(ext))
            files.extend(WALL_DIR.glob(ext.upper()))
    # unique
    uniq = []
    seen = set()
    for f in sorted(files, key=lambda x: x.name.lower()):
        if str(f) in seen:
            continue
        seen.add(str(f))
        uniq.append(f)
    items = []
    for f in uniq:
        it = Item(
            title=f.name,
            subtitle="Apply wallpaper + palette",
            icon_name="image-x-generic",
            pixbuf=None,  # lazy loaded
            action=lambda p=f: apply_wallpaper(p),
            kind="wall",
            search_text=f.name.lower(),
        )
        it._wall_path = str(f)
        items.append(it)
    if not items:
        items.append(Item("No wallpapers", f"No images in {WALL_DIR}", icon_name="dialog-warning", kind="info"))
    return items


def apply_wallpaper(path, on_done=None):
    path = str(path)
    try:
        subprocess.Popen(["feh", "--bg-fill", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass

    def worker():
        if THEME_SCRIPT.exists():
            try:
                subprocess.run([str(THEME_SCRIPT), path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               timeout=15)
            except Exception:
                pass
        if on_done:
            GLib.idle_add(on_done)

    threading.Thread(target=worker, daemon=True).start()


class LauncherWindow(Gtk.Window):
    MODES = ["apps", "run", "windows", "ssh", "wallpapers"]
    MODE_LABELS = {
        "apps": "  Apps",
        "run": "  Run",
        "windows": "  Windows",
        "ssh": "󰣀  SSH",
        "wallpapers": "󰸉  Wallpapers",
    }

    def __init__(self, start_mode="apps"):
        super().__init__(title="Launcher")
        self.set_decorated(False)
        self.set_keep_above(True)
        self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_default_size(760, 500)
        self.set_resizable(False)
        self._ready = False
        self._has_focus = False
        self._setup_visual()
        self.connect("draw", self.on_draw)
        self.connect("key-press-event", self.on_key)
        self.connect("focus-in-event", self.on_focus_in)
        self.connect("focus-out-event", self.on_focus_out)
        self.connect("destroy", lambda *_: self.close_launcher())

        self.palette = read_palette()
        self.mode = start_mode if start_mode in self.MODES else "apps"
        self.items = []
        self.filtered = []
        self.item_widgets = []
        self.selected_index = -1
        self.icon_cache = {}
        self.wall_cache = {}
        self._activating = False
        self._thumb_gen = 0
        self._last_activation_ts = 0
        self._css_provider = None

        self.apply_css()

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        root.get_style_context().add_class("root")
        self.add(root)

        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text("search apps, commands, windows, hosts, wallpapers...")
        self.search.get_style_context().add_class("search")
        self.search.connect("changed", self.on_search_changed)
        self.search.connect("activate", self.on_activate_entry)
        self.search.connect("key-press-event", self.on_search_key)
        root.pack_start(self.search, False, False, 0)

        # mode bar
        modebar = Gtk.Box(spacing=8)
        modebar.get_style_context().add_class("modebar")
        root.pack_start(modebar, False, False, 0)
        self.mode_buttons = {}
        for m in self.MODES:
            b = Gtk.Button(label=self.MODE_LABELS[m])
            b.get_style_context().add_class("mode-btn")
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.connect("clicked", self.on_mode_clicked, m)
            modebar.pack_start(b, True, True, 0)
            self.mode_buttons[m] = b

        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        root.pack_start(self.scroll, True, True, 0)

        self.flow = Gtk.FlowBox()
        self.flow.set_selection_mode(Gtk.SelectionMode.NONE)
        self.flow.set_activate_on_single_click(False)
        self.flow.set_homogeneous(False)
        self.flow.set_row_spacing(2)
        self.flow.set_column_spacing(4)
        self.flow.set_valign(Gtk.Align.START)
        self.flow.set_min_children_per_line(1)
        self.flow.set_max_children_per_line(2)
        self.flow.set_can_focus(False)
        self.scroll.add(self.flow)

        self.hint = Gtk.Label(label="Tab cambia modo · Enter abre · Esc cierra")
        self.hint.set_xalign(0)
        self.hint.get_style_context().add_class("hint")
        root.pack_start(self.hint, False, False, 0)

        self.load_mode(self.mode)
        GLib.idle_add(self._finish_startup)

    def _finish_startup(self):
        self.search.grab_focus()
        # Mark ready after focus settles.
        GLib.timeout_add(250, self._mark_ready)
        return False

    def _mark_ready(self):
        self._ready = True
        return False

    def _setup_visual(self):
        screen = self.get_screen()
        visual = screen.get_rgba_visual() if screen else None
        if visual:
            self.set_visual(visual)
        self.set_app_paintable(True)

    def _rounded_rect(self, cr, x, y, w, h, r):
        r = max(0, min(r, min(w, h) / 2))
        cr.new_sub_path()
        cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
        cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
        cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
        cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
        cr.close_path()

    def _hex_rgba(self, value, alpha=1.0):
        v = (value or "#000000").strip().lstrip("#")
        if len(v) != 6:
            v = "000000"
        return tuple(int(v[i:i+2], 16) / 255.0 for i in (0, 2, 4)) + (alpha,)

    def on_draw(self, widget, cr):
        w = widget.get_allocated_width()
        h = widget.get_allocated_height()
        radius = 1
        border = 10.0
        # Clear full surface so rounded corners are truly transparent (no square ghost border).
        cr.save()
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.restore()

        cr.set_operator(cairo.OPERATOR_OVER)
        # Single border, inset by half stroke so corners/edges render fully.
        inset = border / 2.0
        x, y, ww, hh = inset, inset, max(1, w - inset * 2), max(1, h - inset * 2)
        self._rounded_rect(cr, x, y, ww, hh, radius)
        cr.set_source_rgba(*self._hex_rgba(self.palette.get("BG", "#0A0E0F"), 0.98))
        cr.fill_preserve()
        cr.set_source_rgba(*self._hex_rgba(self.palette.get("ACCENT", "#E0284E"), 1.0))
        cr.set_line_width(border)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.stroke()
        return False

    def close_launcher(self):
        try:
            if Gtk.main_level() > 0:
                Gtk.main_quit()
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass

    def apply_css(self):
        provider = Gtk.CssProvider()
        css = css_for_palette(self.palette)
        if isinstance(css, str):
            css = css.encode("utf-8")
        provider.load_from_data(css)
        screen = Gdk.Screen.get_default()
        old = getattr(self, "_css_provider", None)
        if old is not None:
            try:
                Gtk.StyleContext.remove_provider_for_screen(screen, old)
            except Exception:
                pass
        self._css_provider = provider
        Gtk.StyleContext.add_provider_for_screen(
            screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

    def set_mode_active_style(self):
        for m, b in self.mode_buttons.items():
            ctx = b.get_style_context()
            if m == self.mode:
                ctx.add_class("active")
            else:
                ctx.remove_class("active")

    def on_focus_in(self, _widget, _event):
        self._has_focus = True
        return False

    def _pointer_inside(self):
        try:
            display = Gdk.Display.get_default()
            seat = display.get_default_seat() if display else None
            pointer = seat.get_pointer() if seat else None
            win = self.get_window()
            if pointer is None or win is None:
                return None
            res = win.get_device_position(pointer)
            if isinstance(res, tuple) and len(res) == 4:
                _w, x, y, state = res
            elif isinstance(res, tuple) and len(res) == 3:
                x, y, state = res
            else:
                return None
            pressed = bool(state & (Gdk.ModifierType.BUTTON1_MASK | Gdk.ModifierType.BUTTON2_MASK | Gdk.ModifierType.BUTTON3_MASK))
            alloc = self.get_allocation()
            inside = (0 <= x <= alloc.width and 0 <= y <= alloc.height)
            return inside, pressed
        except Exception:
            return None

    def on_focus_out(self, _widget, _event):
        # Close launcher when user clicks outside / focus leaves.
        if not self._ready or not self._has_focus:
            return False

        info = self._pointer_inside()
        if info is not None:
            inside, pressed = info
            # Don't close while user is pressing/clicking inside.
            if inside and pressed:
                return False
            # Pointer clearly outside => close immediately.
            if not inside:
                self.close_launcher()
                return False

        # If pointer is inside (or unknown), allow brief focus churn after activation.
        now = GLib.get_monotonic_time()
        if now - getattr(self, '_last_activation_ts', 0) < 800 * 1000:
            return False

        GLib.timeout_add(120, self._close_if_unfocused)
        return False

    def _close_if_unfocused(self):
        if not self._ready:
            return False
        try:
            if self.has_toplevel_focus() or self.is_active():
                return False
        except Exception:
            pass
        try:
            if self.search.has_focus():
                return False
        except Exception:
            pass
        info = self._pointer_inside()
        if info is not None and info[0]:
            return False
        self.close_launcher()
        return False

    def on_mode_clicked(self, _btn, mode):
        self.load_mode(mode)

    def on_search_changed(self, _entry):
        self.refilter(self.search.get_text())

    def on_activate_entry(self, _entry):
        # Enter in search: run command in run mode if no visible selection,
        # else activate selected.
        if self.mode == "run":
            text = self.search.get_text().strip()
            # if text matches a visible item title exactly, prefer item action
            if self.selected_index >= 0 and self.selected_index < len(self.filtered):
                item = self.filtered[self.selected_index]
                if not text or text == item.title or item.title.lower().startswith(text.lower()):
                    self.activate_item(item)
                    return
            if text:
                run_command(text)
                self.hint.set_text(f"Ejecutado: {text}")
                return
        if 0 <= self.selected_index < len(self.filtered):
            self.activate_item(self.filtered[self.selected_index])

    def reload_palette(self):
        self.palette = read_palette()
        self.apply_css()
        self.set_mode_active_style()
        self.queue_draw()
        return False

    def on_wallpaper_applied(self):
        # Re-read palette after wallpaper-theme.sh finishes.
        self.reload_palette()
        self.hint.set_text("Wallpaper aplicado. Paleta actualizada.")
        return False

    def apply_wallpaper_action(self, path):
        self.hint.set_text(f"Aplicando {Path(path).name}...")
        apply_wallpaper(path, on_done=self.on_wallpaper_applied)

    def load_mode(self, mode):
        self.mode = mode
        self.set_mode_active_style()
        self.search.set_text("")
        self.flow.set_homogeneous(mode == "wallpapers")
        if mode == "apps":
            self.items = desktop_entries()
            self.hint.set_text("Apps · ↑↓ elige · Enter abre · ←→ cambia módulo · hover resalta")
            self.flow.set_min_children_per_line(2)
            self.flow.set_max_children_per_line(2)
        elif mode == "run":
            self.items = desktop_entries()
            self.hint.set_text("Run · escribe comando + Enter · ←→ cambia módulo")
            self.flow.set_min_children_per_line(2)
            self.flow.set_max_children_per_line(2)
        elif mode == "windows":
            self.items = load_windows()
            self.hint.set_text("Windows · ↑↓ elige · Enter enfoca · ←→ cambia módulo")
            self.flow.set_min_children_per_line(1)
            self.flow.set_max_children_per_line(1)
        elif mode == "ssh":
            self.items = load_ssh_hosts()
            self.hint.set_text("SSH · ↑↓ elige · Enter conecta · ←→ cambia módulo")
            self.flow.set_min_children_per_line(1)
            self.flow.set_max_children_per_line(1)
        elif mode == "wallpapers":
            self.items = []
            for f in load_wallpapers():
                # load_wallpapers() returns Item with default action; override to refresh palette in this window.
                if getattr(f, 'kind', '') == 'wall' and hasattr(f, '_wall_path'):
                    f.action = lambda p=f._wall_path: self.apply_wallpaper_action(p)
                self.items.append(f)
            self.hint.set_text("Wallpapers · hover resalta · ↑↓ elige · Enter aplica · ←→ cambia módulo")
            self.flow.set_min_children_per_line(2)
            self.flow.set_max_children_per_line(2)
        self.refilter("")
        GLib.idle_add(self.search.grab_focus)

    def refilter(self, text):
        q = (text or "").strip().lower()
        if not q:
            self.filtered = list(self.items)
        else:
            self.filtered = [i for i in self.items if q in i.search_text]
        self.rebuild_flow()

    def clear_flow(self):
        for child in self.flow.get_children():
            self.flow.remove(child)
        self.item_widgets = []

    def rebuild_flow(self):
        self.clear_flow()
        self._thumb_gen += 1
        gen = self._thumb_gen
        # limit for performance
        limit = 200 if self.mode != "wallpapers" else 500
        show = self.filtered[:limit]
        for idx, item in enumerate(show):
            widget = self.build_item_widget(item, idx)
            fb = Gtk.FlowBoxChild()
            fb.add(widget)
            fb._item_index = idx
            fb.set_can_focus(False)  # avoid focus jumps on hover
            self.flow.add(fb)
            self.item_widgets.append((fb, widget))
        self.flow.show_all()
        # Select first item by default (keyboard-friendly), without scrolling weirdly.
        if show:
            self.select_index(0, scroll=False)
        else:
            self.selected_index = -1

        if self.mode == "wallpapers":
            self.start_wallpaper_thumb_load(gen, show)

    def build_item_widget(self, item, idx):
        if self.mode == "wallpapers":
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            box.get_style_context().add_class("wall-item")
            box.set_can_focus(False)

            frame = Gtk.AspectFrame(xalign=0.5, yalign=0.5, ratio=16.0/9.0, obey_child=False)
            frame.set_shadow_type(Gtk.ShadowType.NONE)
            img = Gtk.Image()
            img.set_size_request(220, 124)
            pix = self.wall_cache.get(getattr(item, '_wall_path', str(WALL_DIR / item.title)))
            if pix:
                img.set_from_pixbuf(pix)
            else:
                img.set_from_icon_name("image-x-generic", Gtk.IconSize.DIALOG)
            frame.add(img)
            box.pack_start(frame, False, False, 0)

            lbl = Gtk.Label(label=item.title)
            lbl.set_ellipsize(Pango.EllipsizeMode.END)
            lbl.set_max_width_chars(22)
            lbl.set_xalign(0.5)
            lbl.get_style_context().add_class("item-label")
            box.pack_start(lbl, False, False, 0)

            eb = Gtk.EventBox()
            eb.set_visible_window(False)
            eb.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK |
                          Gdk.EventMask.LEAVE_NOTIFY_MASK |
                          Gdk.EventMask.BUTTON_PRESS_MASK |
                          Gdk.EventMask.BUTTON_RELEASE_MASK)
            eb.add(box)
            eb.connect("enter-notify-event", self.on_item_hover, idx)
            eb.connect("leave-notify-event", self.on_item_leave, idx)
            eb.connect("button-press-event", self.on_item_click, idx)
            eb.connect("button-release-event", self.on_item_click, idx)
            eb._item_index = idx
            eb._wall_image = img
            eb._wall_item = item
            return eb

        # App/run/window/ssh row: horizontal like rofi
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        box.get_style_context().add_class("item")
        box.set_can_focus(False)

        img = Gtk.Image()
        icon_size = 22 if self.mode in ("apps", "run") else 20
        pix = self.get_icon_pixbuf(item, icon_size)
        if pix:
            img.set_from_pixbuf(pix)
        else:
            img.set_from_icon_name(item.icon_name or "application-x-executable", Gtk.IconSize.LARGE_TOOLBAR)
        img.set_valign(Gtk.Align.CENTER)
        box.pack_start(img, False, False, 0)

        text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        text_box.set_valign(Gtk.Align.CENTER)
        box.pack_start(text_box, True, True, 0)

        lbl = Gtk.Label(label=item.title)
        lbl.set_ellipsize(Pango.EllipsizeMode.END)
        lbl.set_xalign(0.0)
        lbl.get_style_context().add_class("item-label")
        text_box.pack_start(lbl, False, False, 0)

        if item.subtitle and self.mode in ("windows", "ssh"):
            sub = Gtk.Label(label=item.subtitle)
            sub.set_ellipsize(Pango.EllipsizeMode.END)
            sub.set_xalign(0.0)
            sub.get_style_context().add_class("item-sub")
            text_box.pack_start(sub, False, False, 0)

        eb = Gtk.EventBox()
        eb.set_visible_window(False)
        eb.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK |
                      Gdk.EventMask.LEAVE_NOTIFY_MASK |
                      Gdk.EventMask.BUTTON_PRESS_MASK |
                      Gdk.EventMask.BUTTON_RELEASE_MASK)
        eb.add(box)
        eb.connect("enter-notify-event", self.on_item_hover, idx)
        eb.connect("leave-notify-event", self.on_item_leave, idx)
        eb.connect("button-press-event", self.on_item_click, idx)
        eb.connect("button-release-event", self.on_item_click, idx)
        eb._item_index = idx
        return eb


    def get_icon_pixbuf(self, item, size):
        key = (item.icon_name, size)
        if key in self.icon_cache:
            return self.icon_cache[key]
        pb = load_icon_pixbuf(item.icon_name, size)
        self.icon_cache[key] = pb
        return pb

    def get_wall_pixbuf(self, item):
        p = getattr(item, "_wall_path", None)
        if not p:
            p = str(WALL_DIR / item.title)
            item._wall_path = p
        if p in self.wall_cache:
            return self.wall_cache[p]
        pb = load_pixbuf(p, (360, 202), cover=True, radius=12)
        self.wall_cache[p] = pb
        return pb

    def start_wallpaper_thumb_load(self, gen, items):
        # Load thumbs in background, then update images on GTK main thread.
        def worker():
            for item in items:
                if gen != self._thumb_gen or self.mode != "wallpapers":
                    return
                p = getattr(item, "_wall_path", str(WALL_DIR / item.title))
                if p in self.wall_cache:
                    pb = self.wall_cache[p]
                else:
                    pb = load_pixbuf(p, (360, 202), cover=True, radius=12)
                    self.wall_cache[p] = pb
                if gen != self._thumb_gen:
                    return
                GLib.idle_add(self._apply_wall_thumb, gen, p, pb)

        threading.Thread(target=worker, daemon=True).start()

    def _apply_wall_thumb(self, gen, path, pb):
        if gen != self._thumb_gen or self.mode != "wallpapers" or pb is None:
            return False
        for fb, w in self.item_widgets:
            item = getattr(w, "_wall_item", None)
            img = getattr(w, "_wall_image", None)
            if item is None or img is None:
                continue
            if getattr(item, "_wall_path", None) == path:
                img.set_from_pixbuf(pb)
        return False

    # ---------- hover (visual only, NO selection, NO scroll) ----------
    def on_item_hover(self, widget, _event, idx):
        box = widget.get_child()
        if box:
            box.get_style_context().add_class("hover")
        return False

    def on_item_leave(self, widget, _event, idx):
        box = widget.get_child()
        if box:
            box.get_style_context().remove_class("hover")
        return False

    def on_item_click(self, _widget, event, idx):
        # Activate on release (more reliable than press with focus changes).
        if event.button != 1:
            return False
        if event.type == Gdk.EventType.BUTTON_RELEASE:
            self.select_index(idx, scroll=False)
            self.activate_index(idx)
            return True
        if event.type == Gdk.EventType.BUTTON_PRESS:
            # select on press for responsiveness
            self.select_index(idx, scroll=False)
            return True
        return False

    def on_child_activated(self, _flow, child):
        idx = getattr(child, "_item_index", -1)
        if idx >= 0:
            self.activate_index(idx)

    def on_selection_changed_guard(self, flowbox):
        # Ignore flowbox-driven selection changes (e.g. hover/focus side effects).
        # We manage selection ourselves.
        pass

    def select_index(self, idx, scroll=True):
        if idx < 0 or idx >= len(self.item_widgets):
            return
        # remove old selected class
        if 0 <= self.selected_index < len(self.item_widgets):
            _, oldw = self.item_widgets[self.selected_index]
            # oldw is EventBox; its child is the box
            child_box = oldw.get_child()
            if child_box:
                child_box.get_style_context().remove_class("selected")
        self.selected_index = idx
        _, neww = self.item_widgets[idx]
        child_box = neww.get_child()
        if child_box:
            child_box.get_style_context().add_class("selected")
        fb = self.item_widgets[idx][0]
        if scroll:
            self.scroll_to_child(fb)

    def scroll_to_child(self, fb):
        # Scroll only when needed (keyboard nav), not on hover.
        adj = self.scroll.get_vadjustment()
        if not adj:
            return
        alloc = fb.get_allocation()
        # translate allocation to scroll coords
        res = fb.translate_coordinates(self.flow, 0, 0)
        if not res:
            return
        if isinstance(res, tuple) and len(res) == 3:
            success, _x, y = res
            if not success:
                return
        elif isinstance(res, tuple) and len(res) == 2:
            _x, y = res
        else:
            return
        child_top = y
        child_bottom = y + alloc.height
        view_top = adj.get_value()
        view_bottom = view_top + adj.get_page_size()
        margin = 20
        if child_top < view_top + margin:
            adj.set_value(max(adj.get_lower(), child_top - margin))
        elif child_bottom > view_bottom - margin:
            adj.set_value(min(adj.get_upper() - adj.get_page_size(), child_bottom - adj.get_page_size() + margin))

    def activate_index(self, idx):
        if idx < 0 or idx >= len(self.filtered):
            return
        self.activate_item(self.filtered[idx])

    def activate_item(self, item):
        # Allow repeated activations (same option can be launched N times).
        self._last_activation_ts = GLib.get_monotonic_time()
        try:
            item.action()
        except Exception as e:
            self.hint.set_text(f"Error: {e}")
        # Keep launcher open so user can launch the same item multiple times.

    def on_key(self, _widget, event):
        return self.handle_key(event)

    def on_search_key(self, _widget, event):
        # Intercept navigation/mode keys from the search entry so they control the UI.
        key = Gdk.keyval_name(event.keyval)
        ctrl = bool(event.state & Gdk.ModifierType.CONTROL_MASK)
        if key in ("Up", "Down", "Page_Down", "Page_Up", "Tab", "ISO_Left_Tab", "Escape", "Left", "Right"):
            return self.handle_key(event)
        if key in ("Return", "KP_Enter"):
            return self.handle_key(event)
        return False

    def handle_key(self, event):
        key = Gdk.keyval_name(event.keyval)
        ctrl = bool(event.state & Gdk.ModifierType.CONTROL_MASK)
        shift = bool(event.state & Gdk.ModifierType.SHIFT_MASK)

        if key == "Escape":
            self.close_launcher()
            return True

        # Mode switching: Left/Right (requested). Also Tab.
        if key == "Tab" or key == "ISO_Left_Tab" or (ctrl and key in ("Tab", "ISO_Left_Tab", "Page_Down", "Page_Up")):
            delta = -1 if (shift or key in ("ISO_Left_Tab", "Page_Up")) else 1
            i = self.MODES.index(self.mode)
            self.load_mode(self.MODES[(i + delta) % len(self.MODES)])
            return True

        if key in ("Left", "Right"):
            # Honor explicit request: Left/Right switch modules.
            # Use Ctrl+Left/Right if you need to move cursor inside search text.
            if ctrl:
                return False
            delta = -1 if key == "Left" else 1
            i = self.MODES.index(self.mode)
            self.load_mode(self.MODES[(i + delta) % len(self.MODES)])
            return True

        # List navigation: Up/Down
        if key in ("Down", "Up", "Page_Down", "Page_Up", "Home", "End"):
            self.move_selection(key)
            return True

        if key in ("Return", "KP_Enter"):
            if self.mode == "run" and self.search.get_text().strip():
                text = self.search.get_text().strip()
                # If selected item title matches typed text, launch it; else run command.
                if 0 <= self.selected_index < len(self.filtered):
                    item = self.filtered[self.selected_index]
                    if item.title.lower() == text.lower():
                        self.activate_item(item)
                        return True
                # If there is an exact/obvious selection and user didn't type a shell-like command, prefer selection.
                if 0 <= self.selected_index < len(self.filtered) and not any(c in text for c in " /|&;$><"):
                    # keep selection behavior unless text is clearly a command
                    pass
                run_command(text)
                self.hint.set_text(f"Ejecutado: {text}")
                return True
            if 0 <= self.selected_index < len(self.filtered):
                self.activate_index(self.selected_index)
                return True
            return False

        # type-to-search fallback
        if not self.search.has_focus():
            if event.string and event.string.isprintable() and not ctrl:
                self.search.grab_focus()
                self.search.set_text(self.search.get_text() + event.string)
                self.search.set_position(-1)
                return True
        return False

    def visible_columns(self):
        # approximate columns from flowbox allocation
        n = len(self.item_widgets)
        if n <= 1:
            return 1
        # get first row y positions
        ys = []
        for fb, _ in self.item_widgets:
            res = fb.translate_coordinates(self.flow, 0, 0)
            if not res:
                continue
            # PyGObject may return (x,y) or (ok,x,y)
            if isinstance(res, tuple) and len(res) == 3:
                ok, _x, y = res
                if ok:
                    ys.append(y)
            elif isinstance(res, tuple) and len(res) == 2:
                ys.append(res[1])
        if not ys:
            return 1
        first = ys[0]
        cols = sum(1 for y in ys if abs(y - first) < 10)
        return max(1, cols)

    def move_selection(self, key):
        n = len(self.item_widgets)
        if n == 0:
            return
        idx = self.selected_index if self.selected_index >= 0 else 0
        cols = self.visible_columns()
        if key == "Right":
            idx = min(n - 1, idx + 1)
        elif key == "Left":
            idx = max(0, idx - 1)
        elif key == "Down":
            idx = min(n - 1, idx + cols)
        elif key == "Up":
            idx = max(0, idx - cols)
        elif key == "Page_Down":
            idx = min(n - 1, idx + cols * 3)
        elif key == "Page_Up":
            idx = max(0, idx - cols * 3)
        elif key == "Home":
            idx = 0
        elif key == "End":
            idx = n - 1
        self.select_index(idx, scroll=True)


def main():
    mode = "apps"
    for arg in sys.argv[1:]:
        if arg.startswith("--mode="):
            mode = arg.split("=", 1)[1].strip().lower()
        elif arg in ("apps", "run", "windows", "ssh", "wallpapers", "wall"):
            mode = "wallpapers" if arg == "wall" else arg
    # handle case where called with --mode wallpapers
    if mode == "wall":
        mode = "wallpapers"
    win = LauncherWindow(start_mode=mode)
    win.show_all()
    # avoid initial weird scroll
    win.scroll.get_vadjustment().set_value(0)
    Gtk.main()


if __name__ == "__main__":
    main()
