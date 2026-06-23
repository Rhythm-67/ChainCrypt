# gui/styles.py
# Central theme file for ChainCrypt's GUI.
# All colours, fonts, and sizes live here.
# Change the theme here and the entire app updates.

import customtkinter as ctk

# ── Themes ────────────────────────────────────────────────────────────
DARK = {
    "bg_primary"   : "#1a1a2e",   # deep navy — main background
    "bg_secondary" : "#16213e",   # sidebar / panels
    "bg_tertiary"  : "#0f3460",   # input fields, cards
    "bg_input"     : "#1e2a45",   # text input background

    "accent"       : "#7c6af0",   # purple — buttons, highlights
    "accent_hover" : "#9b8df5",
    "accent_dim"   : "#3d3580",

    "success"      : "#1db954",   # green — online, verified
    "warning"      : "#f59e0b",   # amber — self-destruct timer
    "danger"       : "#ef4444",   # red — tampered blocks, errors
    "info"         : "#3b82f6",   # blue — info badges

    "text_primary" : "#e8e8f0",   # near-white
    "text_secondary": "#8892a4",  # muted
    "text_tertiary": "#4a5568",   # very muted / disabled

    "border"       : "#2d3a50",
    "border_strong": "#4a5568",

    "msg_sent_bg"  : "#2d2060",   # sent message bubble
    "msg_recv_bg"  : "#1e2a45",   # received message bubble
    "msg_expire_bg": "#2d1f00",   # self-destruct message bubble
}

LIGHT = {
    "bg_primary"   : "#f8f9ff",
    "bg_secondary" : "#eef0f8",
    "bg_tertiary"  : "#e0e4f4",
    "bg_input"     : "#ffffff",

    "accent"       : "#534ab7",
    "accent_hover" : "#7c6af0",
    "accent_dim"   : "#cecbf6",

    "success"      : "#15803d",
    "warning"      : "#b45309",
    "danger"       : "#dc2626",
    "info"         : "#1d4ed8",

    "text_primary" : "#1a1a2e",
    "text_secondary": "#4a5568",
    "text_tertiary": "#9ca3af",

    "border"       : "#d1d5db",
    "border_strong": "#9ca3af",

    "msg_sent_bg"  : "#ede9fe",
    "msg_recv_bg"  : "#f3f4f6",
    "msg_expire_bg": "#fffbeb",
}

# ── Fonts ─────────────────────────────────────────────────────────────
FONTS = {
    "title"   : ("Segoe UI", 18, "bold"),
    "heading" : ("Segoe UI", 14, "bold"),
    "body"    : ("Segoe UI", 13),
    "small"   : ("Segoe UI", 11),
    "tiny"    : ("Segoe UI", 10),
    "mono"    : ("Courier New", 11),
    "mono_sm" : ("Courier New", 10),
}

# ── Sizes ─────────────────────────────────────────────────────────────
SIDEBAR_WIDTH    = 240
RIGHT_PANEL_WIDTH= 200
AVATAR_SIZE      = 36
MSG_BUBBLE_RADIUS= 12
CORNER_RADIUS    = 10
BORDER_WIDTH     = 1

# ── Active theme (mutable — changed by toggle) ─────────────────────
_current = "dark"
C = dict(DARK)   # C = the active colour dict, imported by other files


def set_theme(name: str):
    """
    Switch between dark and light mode.
    Call this when the user toggles the theme setting.
    """
    global _current, C
    _current = name
    source = DARK if name == "dark" else LIGHT
    C.update(source)

    # Tell customtkinter to switch too
    ctk.set_appearance_mode(name)


def apply_ctk_theme():
    """
    Configures customtkinter's global colour theme.
    Call once at app startup before creating any widgets.
    """
    ctk.set_default_color_theme("blue")
    ctk.set_appearance_mode(_current)
