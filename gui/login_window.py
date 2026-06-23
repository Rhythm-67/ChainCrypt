# gui/login_window.py
# The first screen the user sees.
# Handles two flows:
#   1. New user  → enter username + passphrase → generates keys → launches app
#   2. Returning → enter username + passphrase → loads keys    → launches app

import customtkinter as ctk
from gui.styles import C, FONTS, CORNER_RADIUS
from core.user import User


class LoginWindow(ctk.CTk):

    def __init__(self, on_login_success):
        """
        on_login_success: callback called with the logged-in User object.
        The main app (main.py) passes this to switch screens.
        """
        super().__init__()
        self.on_login_success = on_login_success

        self.title("ChainCrypt")
        self.geometry("420x560")
        self.resizable(False, False)
        self.configure(fg_color=C["bg_primary"])

        self._build_ui()
        self._center_window()


    def _build_ui(self):
        # ── Logo / header ─────────────────────────────────────────────
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(pady=(40, 20))

        # Lock icon drawn as a label with unicode
        ctk.CTkLabel(
            header, text="🔗",
            font=("Segoe UI", 42),
            text_color=C["accent"]
        ).pack()

        ctk.CTkLabel(
            header, text="ChainCrypt",
            font=FONTS["title"],
            text_color=C["text_primary"]
        ).pack()

        ctk.CTkLabel(
            header, text="Blockchain-secured messaging",
            font=FONTS["small"],
            text_color=C["text_secondary"]
        ).pack()

        # ── Card ──────────────────────────────────────────────────────
        card = ctk.CTkFrame(
            self,
            fg_color   = C["bg_secondary"],
            corner_radius = CORNER_RADIUS,
            border_width  = 1,
            border_color  = C["border"]
        )
        card.pack(padx=40, fill="x")

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(padx=24, pady=24, fill="x")

        # Username
        ctk.CTkLabel(
            inner, text="Username",
            font=FONTS["small"], text_color=C["text_secondary"],
            anchor="w"
        ).pack(fill="x", pady=(0, 4))

        self.username_entry = ctk.CTkEntry(
            inner,
            placeholder_text = "e.g. alice",
            font             = FONTS["body"],
            fg_color         = C["bg_input"],
            border_color     = C["border"],
            text_color       = C["text_primary"],
            corner_radius    = 8,
            height           = 40
        )
        self.username_entry.pack(fill="x", pady=(0, 14))

        # Passphrase
        ctk.CTkLabel(
            inner, text="Passphrase",
            font=FONTS["small"], text_color=C["text_secondary"],
            anchor="w"
        ).pack(fill="x", pady=(0, 4))

        self.pass_entry = ctk.CTkEntry(
            inner,
            placeholder_text = "Strong passphrase",
            show             = "●",
            font             = FONTS["body"],
            fg_color         = C["bg_input"],
            border_color     = C["border"],
            text_color       = C["text_primary"],
            corner_radius    = 8,
            height           = 40
        )
        self.pass_entry.pack(fill="x", pady=(0, 20))

        # Status label (shows errors / loading)
        self.status_label = ctk.CTkLabel(
            inner, text="",
            font=FONTS["small"],
            text_color=C["danger"],
            wraplength=280
        )
        self.status_label.pack(pady=(0, 8))

        # Launch button
        self.launch_btn = ctk.CTkButton(
            inner,
            text          = "Launch ChainCrypt",
            font          = FONTS["body"],
            fg_color      = C["accent"],
            hover_color   = C["accent_hover"],
            corner_radius = 8,
            height        = 42,
            command       = self._on_launch
        )
        self.launch_btn.pack(fill="x")

        # Info note
        ctk.CTkLabel(
            inner,
            text       = "New user? Keys are auto-generated.\nReturning? Your saved keys will be loaded.",
            font       = FONTS["tiny"],
            text_color = C["text_tertiary"],
            justify    = "center"
        ).pack(pady=(12, 0))


    def _on_launch(self):
        username   = self.username_entry.get().strip().lower()
        passphrase = self.pass_entry.get()

        if not username:
            self._set_status("Please enter a username.", "danger")
            return
        if len(username) < 2:
            self._set_status("Username must be at least 2 characters.", "danger")
            return
        if not passphrase:
            self._set_status("Please enter a passphrase.", "danger")
            return
        if len(passphrase) < 6:
            self._set_status("Passphrase must be at least 6 characters.", "danger")
            return

        self._set_status("Loading...", "secondary")
        self.launch_btn.configure(state="disabled", text="Please wait...")
        self.update()

        user = User(username)

        if user.exists():
            # Returning user — try to log in
            success = user.login(passphrase)
            if success:
                self._set_status("", "secondary")
                self.on_login_success(user)
            else:
                self._set_status("Wrong passphrase. Try again.", "danger")
                self.launch_btn.configure(state="normal", text="Launch ChainCrypt")
        else:
            # New user — generate keys
            user.setup(passphrase)
            self._set_status("", "secondary")
            self.on_login_success(user)


    def _set_status(self, text, level="danger"):
        colour = C.get(level, C["danger"])
        self.status_label.configure(text=text, text_color=colour)


    def _center_window(self):
        self.update_idletasks()
        w = self.winfo_width()
        h = self.winfo_height()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x = (sw - w) // 2
        y = (sh - h) // 2
        self.geometry(f"{w}x{h}+{x}+{y}")
