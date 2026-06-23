# gui/notification_panel.py
# The in-app notification tray — sits in the top bar of the chat window.
#
# Components:
#   BellButton  — icon with a red badge showing unread count
#   NotifTray   — dropdown panel showing recent notifications + DND toggle

import customtkinter as ctk
from gui.styles import C, FONTS, CORNER_RADIUS


class BellButton(ctk.CTkFrame):
    """
    A bell icon button with an animated unread count badge.
    Clicking it opens/closes the NotifTray dropdown.
    """

    def __init__(self, parent, on_click, **kwargs):
        super().__init__(parent, fg_color="transparent", **kwargs)
        self.on_click    = on_click
        self._count      = 0
        self._tray_open  = False

        # Bell button
        self.btn = ctk.CTkButton(
            self,
            text          = "🔔",
            font          = ("Segoe UI", 16),
            width         = 36,
            height        = 36,
            fg_color      = "transparent",
            hover_color   = C["bg_tertiary"],
            text_color    = C["text_secondary"],
            corner_radius = 8,
            command       = self._on_click
        )
        self.btn.pack()

        # Badge — red circle with number, positioned on top-right of bell
        self.badge = ctk.CTkLabel(
            self,
            text          = "",
            font          = ("Segoe UI", 9, "bold"),
            text_color    = "white",
            fg_color      = C["danger"],
            corner_radius = 8,
            width         = 18,
            height        = 18
        )
        # Badge is placed as an overlay — hidden by default
        self.badge.place(x=20, y=0)
        self.badge.place_forget()


    def set_count(self, count: int):
        """Updates the badge number. Hides badge if count is 0."""
        self._count = count
        if count > 0:
            display = str(count) if count < 100 else "99+"
            self.badge.configure(text=display)
            self.badge.place(x=20, y=0)
            # Pulse the bell text to draw attention
            self.btn.configure(text_color=C["danger"])
        else:
            self.badge.place_forget()
            self.btn.configure(text_color=C["text_secondary"])


    def _on_click(self):
        self._tray_open = not self._tray_open
        self.on_click(self._tray_open)


    def close_tray(self):
        self._tray_open = False


class NotifTray(ctk.CTkToplevel):
    """
    Dropdown notification tray. Appears below the bell button.
    Shows recent notification history + settings.
    """

    def __init__(self, parent, notif_manager, on_open_chat, x: int, y: int):
        super().__init__(parent)
        self.notif_manager = notif_manager
        self.on_open_chat  = on_open_chat   # callback(chat_id) → open that chat

        # Frameless popup — no title bar, no resize handle
        self.overrideredirect(True)
        self.geometry(f"320x480+{x}+{y}")
        self.configure(fg_color=C["bg_secondary"])
        self.attributes("-topmost", True)

        # Click outside to close
        self.bind("<FocusOut>", lambda e: self._close())

        self._build_ui()
        self.after(100, self.focus_set)


    def _build_ui(self):
        # Header row
        header = ctk.CTkFrame(self, fg_color=C["bg_tertiary"], corner_radius=0)
        header.pack(fill="x")

        ctk.CTkLabel(
            header, text="Notifications",
            font=FONTS["small"], text_color=C["text_primary"]
        ).pack(side="left", padx=12, pady=10)

        # Clear all button
        ctk.CTkButton(
            header, text="Clear all",
            font=FONTS["tiny"], width=64, height=24,
            fg_color="transparent",
            hover_color=C["bg_secondary"],
            text_color=C["text_tertiary"],
            command=self._clear_all
        ).pack(side="right", padx=6)

        # DND + Sound toggles row
        toggles = ctk.CTkFrame(self, fg_color=C["bg_primary"], corner_radius=0)
        toggles.pack(fill="x")

        # Do Not Disturb toggle
        dnd_row = ctk.CTkFrame(toggles, fg_color="transparent")
        dnd_row.pack(fill="x", padx=12, pady=6)

        ctk.CTkLabel(
            dnd_row, text="Do Not Disturb",
            font=FONTS["small"], text_color=C["text_secondary"]
        ).pack(side="left")

        self.dnd_switch = ctk.CTkSwitch(
            dnd_row,
            text          = "",
            width         = 44,
            height        = 22,
            fg_color      = C["border"],
            progress_color= C["danger"],
            command       = self._toggle_dnd
        )
        self.dnd_switch.pack(side="right")
        if self.notif_manager.dnd:
            self.dnd_switch.select()

        # Sound toggle
        sound_row = ctk.CTkFrame(toggles, fg_color="transparent")
        sound_row.pack(fill="x", padx=12, pady=(0, 6))

        ctk.CTkLabel(
            sound_row, text="Sound alerts",
            font=FONTS["small"], text_color=C["text_secondary"]
        ).pack(side="left")

        self.sound_switch = ctk.CTkSwitch(
            sound_row,
            text           = "",
            width          = 44,
            height         = 22,
            fg_color       = C["border"],
            progress_color = C["accent"],
            command        = self._toggle_sound
        )
        self.sound_switch.pack(side="right")
        if self.notif_manager.sound_on:
            self.sound_switch.select()

        # Divider
        ctk.CTkFrame(self, height=1, fg_color=C["border"]).pack(fill="x")

        # Notification history list
        self.history_scroll = ctk.CTkScrollableFrame(
            self, fg_color="transparent",
            scrollbar_button_color=C["border"]
        )
        self.history_scroll.pack(fill="both", expand=True)

        self._load_history()


    def _load_history(self):
        """Populates the notification list from history."""
        for w in self.history_scroll.winfo_children():
            w.destroy()

        history = self.notif_manager.get_history()

        if not history:
            ctk.CTkLabel(
                self.history_scroll,
                text       = "No notifications yet",
                font       = FONTS["small"],
                text_color = C["text_tertiary"]
            ).pack(pady=30)
            return

        for notif in history:
            self._notif_row(notif)


    def _notif_row(self, notif: dict):
        """Renders one notification entry."""
        row = ctk.CTkFrame(
            self.history_scroll,
            fg_color      = C["bg_secondary"],
            corner_radius = 8,
            cursor        = "hand2"
        )
        row.pack(fill="x", padx=8, pady=3)

        inner = ctk.CTkFrame(row, fg_color="transparent")
        inner.pack(fill="x", padx=10, pady=8)

        # Avatar initials
        colours = [C["accent"], "#e84393", "#1db954", "#f59e0b", "#3b82f6"]
        colour  = colours[sum(ord(c) for c in notif["sender"]) % len(colours)]

        av = ctk.CTkFrame(inner, width=28, height=28,
                          fg_color=colour, corner_radius=14)
        av.pack(side="left", padx=(0, 8))
        av.pack_propagate(False)
        ctk.CTkLabel(
            av,
            text       = notif["sender"][:2].upper(),
            font       = ("Segoe UI", 9, "bold"),
            text_color = "white"
        ).place(relx=0.5, rely=0.5, anchor="center")

        # Text
        text_frame = ctk.CTkFrame(inner, fg_color="transparent")
        text_frame.pack(side="left", fill="x", expand=True)

        top_row = ctk.CTkFrame(text_frame, fg_color="transparent")
        top_row.pack(fill="x")

        ctk.CTkLabel(
            top_row,
            text       = notif["sender"],
            font       = FONTS["small"],
            text_color = C["text_primary"],
            anchor     = "w"
        ).pack(side="left")

        ctk.CTkLabel(
            top_row,
            text       = notif["time"],
            font       = FONTS["tiny"],
            text_color = C["text_tertiary"]
        ).pack(side="right")

        ctk.CTkLabel(
            text_frame,
            text       = notif["preview"],
            font       = FONTS["tiny"],
            text_color = C["text_secondary"],
            anchor     = "w",
            wraplength = 200
        ).pack(fill="x")

        # Click to open that chat
        chat_id = notif["chat_id"]
        row.bind("<Button-1>",  lambda e, c=chat_id: self._open_chat(c))
        inner.bind("<Button-1>", lambda e, c=chat_id: self._open_chat(c))


    def _open_chat(self, chat_id: str):
        self.on_open_chat(chat_id)
        self._close()


    def _toggle_dnd(self):
        self.notif_manager.set_dnd(self.dnd_switch.get() == 1)


    def _toggle_sound(self):
        self.notif_manager.set_sound(self.sound_switch.get() == 1)


    def _clear_all(self):
        self.notif_manager.clear_history()
        self.notif_manager.mark_all_read()
        self._load_history()


    def _close(self):
        try:
            self.destroy()
        except Exception:
            pass
