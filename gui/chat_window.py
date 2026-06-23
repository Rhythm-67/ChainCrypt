# gui/chat_window.py
# The main application window.
# Three-panel layout:
#   Left   = sidebar (contacts + groups)
#   Centre = chat messages
#   Right  = chain status panel

import time
import threading
import customtkinter as ctk
from tkinter import messagebox

from gui.styles import (C, FONTS, SIDEBAR_WIDTH, RIGHT_PANEL_WIDTH,
                        CORNER_RADIUS, AVATAR_SIZE)
from core.user          import User
from core.network       import NetworkManager
from core.notifications import NotificationManager


class ChatWindow(ctk.CTk):

    def __init__(self, user: User):
        super().__init__()
        self.user    = user
        self.network = NetworkManager(user, port=user.get_settings().get("port", 5000))

        # Notification manager — initialised before UI so callbacks can be set
        self.notifs = NotificationManager(user.username)

        self.active_chat_id   = None
        self.active_chat_type = None
        self.typing_labels    = {}
        self._typing_timer    = None
        self._notif_tray      = None   # the open dropdown tray (if any)

        self.title(f"ChainCrypt — {user.username}")
        self.geometry("1100x700")
        self.minsize(800, 600)
        self.configure(fg_color=C["bg_primary"])

        self._build_ui()
        self._setup_network_callbacks()
        self._setup_notification_callbacks()
        self._start_network()
        self._refresh_sidebar()
        self._start_expiry_checker()

        # Track window focus for smart notification suppression
        self.bind("<FocusIn>",  lambda e: self.notifs.set_window_focused(True))
        self.bind("<FocusOut>", lambda e: self.notifs.set_window_focused(False))

        self._center_window()


    # ==================================================================
    # UI CONSTRUCTION
    # ==================================================================

    def _build_ui(self):
        # Root grid: sidebar | chat | right panel
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._build_sidebar()
        self._build_chat_area()
        self._build_right_panel()


    # ── Sidebar ───────────────────────────────────────────────────────
    def _build_sidebar(self):
        self.sidebar = ctk.CTkFrame(
            self, width=SIDEBAR_WIDTH,
            fg_color=C["bg_secondary"],
            corner_radius=0
        )
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)
        self.sidebar.grid_rowconfigure(2, weight=1)

        # App title
        title_bar = ctk.CTkFrame(self.sidebar, fg_color=C["bg_tertiary"], corner_radius=0)
        title_bar.grid(row=0, column=0, sticky="ew", padx=0)

        ctk.CTkLabel(
            title_bar, text="⛓ ChainCrypt",
            font=FONTS["heading"], text_color=C["accent"]
        ).pack(side="left", padx=14, pady=12)

        # Bell notification button — top-right of title bar
        from gui.notification_panel import BellButton
        self.bell_btn = BellButton(title_bar, on_click=self._toggle_notif_tray)
        self.bell_btn.pack(side="right", padx=8, pady=8)

        # Search bar
        search_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        search_frame.grid(row=1, column=0, sticky="ew", padx=10, pady=(8, 0))

        self.search_entry = ctk.CTkEntry(
            search_frame, placeholder_text="Search...",
            font=FONTS["small"], height=32,
            fg_color=C["bg_input"], border_color=C["border"],
            text_color=C["text_primary"]
        )
        self.search_entry.pack(fill="x")
        self.search_entry.bind("<KeyRelease>", self._on_search)

        # Scrollable conversation list
        self.conv_scroll = ctk.CTkScrollableFrame(
            self.sidebar, fg_color="transparent",
            scrollbar_button_color=C["border"]
        )
        self.conv_scroll.grid(row=2, column=0, sticky="nsew", padx=0, pady=4)

        # Footer — current user + settings
        footer = ctk.CTkFrame(self.sidebar, fg_color=C["bg_tertiary"], corner_radius=0)
        footer.grid(row=3, column=0, sticky="ew")

        self._build_avatar_label(footer, self.user.username, size=28).pack(side="left", padx=10, pady=8)

        ctk.CTkLabel(
            footer, text=self.user.username,
            font=FONTS["small"], text_color=C["text_primary"]
        ).pack(side="left")

        ctk.CTkButton(
            footer, text="+ DM", width=50, height=26,
            font=FONTS["tiny"],
            fg_color=C["accent_dim"], hover_color=C["accent"],
            text_color=C["text_primary"],
            command=self._open_add_contact_dialog
        ).pack(side="right", padx=6, pady=8)

        ctk.CTkButton(
            footer, text="+ Group", width=60, height=26,
            font=FONTS["tiny"],
            fg_color=C["accent_dim"], hover_color=C["accent"],
            text_color=C["text_primary"],
            command=self._open_create_group_dialog
        ).pack(side="right", padx=0, pady=8)


    # ── Chat area ─────────────────────────────────────────────────────
    def _build_chat_area(self):
        self.chat_frame = ctk.CTkFrame(self, fg_color=C["bg_primary"], corner_radius=0)
        self.chat_frame.grid(row=0, column=1, sticky="nsew")
        self.chat_frame.grid_rowconfigure(1, weight=1)
        self.chat_frame.grid_columnconfigure(0, weight=1)

        # Top header bar
        self.chat_header = ctk.CTkFrame(
            self.chat_frame, height=54,
            fg_color=C["bg_secondary"], corner_radius=0
        )
        self.chat_header.grid(row=0, column=0, sticky="ew")
        self.chat_header.grid_propagate(False)

        self.header_name = ctk.CTkLabel(
            self.chat_header, text="Select a conversation",
            font=FONTS["heading"], text_color=C["text_secondary"]
        )
        self.header_name.pack(side="left", padx=16, pady=10)

        self.header_status = ctk.CTkLabel(
            self.chat_header, text="",
            font=FONTS["tiny"], text_color=C["success"]
        )
        self.header_status.pack(side="left", padx=0)

        # Chain explorer button
        self.explorer_btn = ctk.CTkButton(
            self.chat_header, text="Chain Explorer",
            font=FONTS["tiny"], width=110, height=28,
            fg_color=C["bg_tertiary"], hover_color=C["border"],
            text_color=C["text_secondary"],
            command=self._open_chain_explorer
        )
        self.explorer_btn.pack(side="right", padx=10)

        # Verify key button
        self.verify_btn = ctk.CTkButton(
            self.chat_header, text="Verify Key",
            font=FONTS["tiny"], width=80, height=28,
            fg_color=C["bg_tertiary"], hover_color=C["border"],
            text_color=C["text_secondary"],
            command=self._open_key_verify
        )
        self.verify_btn.pack(side="right", padx=0)

        # Messages scroll area
        self.messages_scroll = ctk.CTkScrollableFrame(
            self.chat_frame, fg_color=C["bg_primary"],
            scrollbar_button_color=C["border"]
        )
        self.messages_scroll.grid(row=1, column=0, sticky="nsew", padx=0, pady=0)
        self.messages_scroll.grid_columnconfigure(0, weight=1)

        # Typing indicator
        self.typing_label = ctk.CTkLabel(
            self.chat_frame, text="",
            font=FONTS["tiny"], text_color=C["text_tertiary"]
        )
        self.typing_label.grid(row=2, column=0, sticky="w", padx=20, pady=(0, 2))

        # Input bar
        self._build_input_bar()


    def _build_input_bar(self):
        input_frame = ctk.CTkFrame(
            self.chat_frame, fg_color=C["bg_secondary"],
            corner_radius=0, border_width=1,
            border_color=C["border"]
        )
        input_frame.grid(row=3, column=0, sticky="ew", padx=0, pady=0)

        inner = ctk.CTkFrame(input_frame, fg_color="transparent")
        inner.pack(fill="x", padx=12, pady=10)

        # Text input
        self.message_input = ctk.CTkTextbox(
            inner, height=52, font=FONTS["body"],
            fg_color=C["bg_input"], border_color=C["border"],
            text_color=C["text_primary"], corner_radius=8,
            wrap="word"
        )
        self.message_input.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.message_input.bind("<Return>", self._on_enter_pressed)
        self.message_input.bind("<KeyRelease>", self._on_typing)

        right_btns = ctk.CTkFrame(inner, fg_color="transparent")
        right_btns.pack(side="right", fill="y")

        # Self-destruct timer button
        self.ttl_btn = ctk.CTkButton(
            right_btns, text="⏱ Timer", width=72, height=24,
            font=FONTS["tiny"],
            fg_color=C["bg_tertiary"], hover_color=C["warning"],
            text_color=C["text_secondary"],
            command=self._toggle_ttl
        )
        self.ttl_btn.pack(pady=(0, 4))

        self.ttl_active   = False
        self.ttl_seconds  = 300   # default 5 minutes

        # Send button
        self.send_btn = ctk.CTkButton(
            right_btns, text="Send →", width=72, height=24,
            font=FONTS["small"],
            fg_color=C["accent"], hover_color=C["accent_hover"],
            text_color="white",
            command=self._send_message
        )
        self.send_btn.pack()


    # ── Right info panel ──────────────────────────────────────────────
    def _build_right_panel(self):
        self.right_panel = ctk.CTkFrame(
            self, width=RIGHT_PANEL_WIDTH,
            fg_color=C["bg_secondary"], corner_radius=0
        )
        self.right_panel.grid(row=0, column=2, sticky="nsew")
        self.right_panel.grid_propagate(False)

        ctk.CTkLabel(
            self.right_panel, text="Chain Status",
            font=FONTS["small"], text_color=C["text_tertiary"]
        ).pack(pady=(14, 4), padx=12, anchor="w")

        self.chain_status_frame = ctk.CTkFrame(
            self.right_panel, fg_color=C["bg_tertiary"],
            corner_radius=8
        )
        self.chain_status_frame.pack(fill="x", padx=10, pady=(0, 10))

        self.lbl_blocks   = self._stat_row(self.chain_status_frame, "Blocks", "0")
        self.lbl_valid    = self._stat_row(self.chain_status_frame, "Integrity", "—")
        self.lbl_peers    = self._stat_row(self.chain_status_frame, "Online peers", "0")

        ctk.CTkLabel(
            self.right_panel, text="Network",
            font=FONTS["small"], text_color=C["text_tertiary"]
        ).pack(pady=(8, 4), padx=12, anchor="w")

        self.peers_frame = ctk.CTkScrollableFrame(
            self.right_panel, fg_color=C["bg_tertiary"],
            corner_radius=8, height=160
        )
        self.peers_frame.pack(fill="x", padx=10)

        self.no_peers_label = ctk.CTkLabel(
            self.peers_frame, text="No peers connected",
            font=FONTS["tiny"], text_color=C["text_tertiary"]
        )
        self.no_peers_label.pack(pady=8)

        # Connect to peer manually
        ctk.CTkLabel(
            self.right_panel, text="Connect to peer",
            font=FONTS["small"], text_color=C["text_tertiary"]
        ).pack(pady=(10, 4), padx=12, anchor="w")

        connect_frame = ctk.CTkFrame(self.right_panel, fg_color="transparent")
        connect_frame.pack(fill="x", padx=10)

        self.peer_ip_entry = ctk.CTkEntry(
            connect_frame, placeholder_text="IP address",
            font=FONTS["tiny"], height=28,
            fg_color=C["bg_input"], border_color=C["border"],
            text_color=C["text_primary"]
        )
        self.peer_ip_entry.pack(fill="x", pady=(0, 4))

        self.peer_port_entry = ctk.CTkEntry(
            connect_frame, placeholder_text="Port (default 5000)",
            font=FONTS["tiny"], height=28,
            fg_color=C["bg_input"], border_color=C["border"],
            text_color=C["text_primary"]
        )
        self.peer_port_entry.pack(fill="x", pady=(0, 6))

        ctk.CTkButton(
            connect_frame, text="Connect",
            font=FONTS["tiny"], height=28,
            fg_color=C["accent"], hover_color=C["accent_hover"],
            command=self._connect_to_peer
        ).pack(fill="x")


    # ==================================================================
    # SIDEBAR — conversation list
    # ==================================================================

    def _refresh_sidebar(self, filter_text=""):
        # Clear existing items
        for w in self.conv_scroll.winfo_children():
            w.destroy()

        convs = self.user.list_conversations()

        dms     = [c for c in convs if c["type"] == "dm"]
        groups  = [c for c in convs if c["type"] == "group"]

        if filter_text:
            dms    = [c for c in dms    if filter_text in c["name"].lower()]
            groups = [c for c in groups if filter_text in c["name"].lower()]

        self._section_label("Direct Messages")
        if dms:
            for conv in dms:
                self._conv_item(conv)
        else:
            ctk.CTkLabel(
                self.conv_scroll, text="No DMs yet",
                font=FONTS["tiny"], text_color=C["text_tertiary"]
            ).pack(padx=12, pady=2, anchor="w")

        self._section_label("Groups")
        if groups:
            for conv in groups:
                self._conv_item(conv)
        else:
            ctk.CTkLabel(
                self.conv_scroll, text="No groups yet",
                font=FONTS["tiny"], text_color=C["text_tertiary"]
            ).pack(padx=12, pady=2, anchor="w")


    def _section_label(self, text):
        ctk.CTkLabel(
            self.conv_scroll, text=text.upper(),
            font=("Segoe UI", 9, "bold"),
            text_color=C["text_tertiary"]
        ).pack(padx=12, pady=(10, 2), anchor="w")


    def _conv_item(self, conv):
        is_active = (conv["chat_id"] == self.active_chat_id)
        bg        = C["accent_dim"] if is_active else "transparent"

        frame = ctk.CTkFrame(
            self.conv_scroll, fg_color=bg,
            corner_radius=8, cursor="hand2"
        )
        frame.pack(fill="x", padx=6, pady=1)
        frame.bind("<Button-1>", lambda e, c=conv: self._open_conversation(c))

        row = ctk.CTkFrame(frame, fg_color="transparent")
        row.pack(fill="x", padx=8, pady=6)
        row.bind("<Button-1>", lambda e, c=conv: self._open_conversation(c))

        # Avatar
        avatar = self._build_avatar_label(row, conv["name"], size=30)
        avatar.pack(side="left", padx=(0, 8))
        avatar.bind("<Button-1>", lambda e, c=conv: self._open_conversation(c))

        # Name + status
        info = ctk.CTkFrame(row, fg_color="transparent")
        info.pack(side="left", fill="x", expand=True)
        info.bind("<Button-1>", lambda e, c=conv: self._open_conversation(c))

        online = self.network.is_peer_online(conv["name"])
        name_color = C["text_primary"] if is_active else C["text_primary"]

        ctk.CTkLabel(
            info, text=conv["name"],
            font=FONTS["small"], text_color=name_color, anchor="w"
        ).pack(fill="x")

        # Online dot
        dot_color = C["success"] if online else C["text_tertiary"]
        status_text = "Online" if online else ("Group" if conv["type"] == "group" else "Offline")
        ctk.CTkLabel(
            info, text=f"● {status_text}",
            font=FONTS["tiny"], text_color=dot_color, anchor="w"
        ).pack(fill="x")

        # Unread count badge (shown on the right side of the row)
        unread = self.notifs.get_unread(conv["chat_id"])
        if unread > 0:
            badge_text = str(unread) if unread < 100 else "99+"
            ctk.CTkLabel(
                row,
                text          = badge_text,
                font          = ("Segoe UI", 9, "bold"),
                text_color    = "white",
                fg_color      = C["danger"],
                corner_radius = 8,
                width         = 20,
                height        = 20
            ).pack(side="right", padx=4)


    # ==================================================================
    # CHAT AREA — loading and displaying messages
    # ==================================================================

    def _open_conversation(self, conv):
        self.active_chat_id   = conv["chat_id"]
        self.active_chat_type = conv["type"]

        # Tell NotificationManager this chat is now active → clears unread badge
        self.notifs.set_active_chat(conv["chat_id"])

        self.header_name.configure(text=conv["name"], text_color=C["text_primary"])

        peers_online = self.network.get_online_peers()
        if conv["type"] == "dm":
            online = conv["name"] in peers_online
            self.header_status.configure(
                text="● Online" if online else "● Offline",
                text_color=C["success"] if online else C["text_tertiary"]
            )
        else:
            members_online = len([m for m in conv.get("members", []) if m in peers_online])
            self.header_status.configure(
                text=f"{members_online} online",
                text_color=C["text_secondary"]
            )

        self._refresh_sidebar()
        self._load_messages()
        self._update_chain_status()


    def _load_messages(self):
        # Clear existing message bubbles
        for w in self.messages_scroll.winfo_children():
            w.destroy()

        if not self.active_chat_id:
            return

        chain    = self.user.get_chain(self.active_chat_id)
        messages = chain.get_messages()

        if not messages:
            ctk.CTkLabel(
                self.messages_scroll,
                text="No messages yet. Say hello!",
                font=FONTS["small"], text_color=C["text_tertiary"]
            ).pack(pady=40)
            return

        for block_dict in messages:
            self._add_message_bubble(block_dict)

        # Scroll to bottom
        self.after(100, lambda: self.messages_scroll._parent_canvas.yview_moveto(1.0))


    def _add_message_bubble(self, block_dict: dict, animate=False):
        is_mine   = block_dict["sender"] == self.user.username
        plaintext = self.user.read_message(block_dict)
        is_expire = block_dict.get("ttl") is not None
        expired   = block_dict.get("encrypted_data") == "[EXPIRED]"

        # Choose colours
        if expired:
            bg_color   = C["bg_tertiary"]
            text_color = C["text_tertiary"]
        elif is_expire:
            bg_color   = C["msg_expire_bg"]
            text_color = C["warning"]
        elif is_mine:
            bg_color   = C["msg_sent_bg"]
            text_color = C["text_primary"]
        else:
            bg_color   = C["msg_recv_bg"]
            text_color = C["text_primary"]

        # Alignment
        anchor = "e" if is_mine else "w"
        side   = "right" if is_mine else "left"

        wrapper = ctk.CTkFrame(
            self.messages_scroll, fg_color="transparent"
        )
        wrapper.pack(fill="x", padx=12, pady=2, anchor=anchor)

        bubble = ctk.CTkFrame(
            wrapper,
            fg_color      = bg_color,
            corner_radius = 12
        )
        bubble.pack(side=side, padx=4)

        # Message text
        ctk.CTkLabel(
            bubble,
            text       = plaintext,
            font       = FONTS["body"],
            text_color = text_color,
            wraplength = 380,
            justify    = "left",
            anchor     = "w"
        ).pack(padx=12, pady=(8, 4), anchor="w")

        # Meta row: block index, timestamp, ttl countdown
        meta_parts = [
            f"Block #{block_dict['index']}",
            block_dict["timestamp"].split(" ")[1][:5],   # HH:MM
        ]
        if is_expire and not expired:
            remaining = int(block_dict["ttl"] - time.time())
            if remaining > 0:
                meta_parts.append(f"⏱ {remaining}s")
        meta_text = "  ·  ".join(meta_parts)

        ctk.CTkLabel(
            bubble,
            text       = meta_text,
            font       = FONTS["tiny"],
            text_color = C["text_tertiary"]
        ).pack(padx=12, pady=(0, 6), anchor="w")


    # ==================================================================
    # SENDING A MESSAGE
    # ==================================================================

    def _send_message(self):
        if not self.active_chat_id:
            messagebox.showinfo("ChainCrypt", "Please select a conversation first.")
            return

        text = self.message_input.get("1.0", "end").strip()
        if not text:
            return

        # Gather recipient public keys
        recipient_keys = self._get_recipient_keys()
        if not recipient_keys:
            messagebox.showerror("ChainCrypt", "Could not find recipient's public key.\nMake sure the contact is added.")
            return

        ttl = self.ttl_seconds if self.ttl_active else None

        # Send + add to chain
        block_dict = self.user.send_message(
            chat_id              = self.active_chat_id,
            chat_type            = self.active_chat_type,
            plaintext            = text,
            recipient_public_keys= recipient_keys,
            ttl_seconds          = ttl
        )

        # Clear input
        self.message_input.delete("1.0", "end")

        # Broadcast to peers
        contacts = self.user.get_contacts()
        if self.active_chat_type == "dm":
            parts = self.active_chat_id.split("_")
            other = parts[2] if parts[1] == self.user.username else parts[1]
            self.network.send_block_to_peer(other, block_dict)
        else:
            groups = self.user.get_groups()
            if self.active_chat_id in groups:
                for member in groups[self.active_chat_id]["members"]:
                    if member != self.user.username:
                        self.network.send_block_to_peer(member, block_dict)

        # Notify peers we stopped typing
        self.network.send_stop_typing(self.active_chat_id)

        # Add bubble to UI
        self._add_message_bubble(block_dict, animate=True)
        self._update_chain_status()

        # Scroll to bottom
        self.after(50, lambda: self.messages_scroll._parent_canvas.yview_moveto(1.0))


    def _on_enter_pressed(self, event):
        # Shift+Enter = newline, Enter alone = send
        if not event.state & 0x1:   # Shift not held
            self._send_message()
            return "break"


    def _get_recipient_keys(self) -> dict:
        """Returns {username: public_key_obj} for the active conversation."""
        keys = {}
        # Always include ourselves (so we can re-read our own sent messages)
        keys[self.user.username] = self.user.public_key

        if self.active_chat_type == "dm":
            parts = self.active_chat_id.split("_")  # dm_alice_bob
            other = parts[2] if parts[1] == self.user.username else parts[1]
            pk = self.user.get_contact_public_key(other)
            if pk:
                keys[other] = pk
        else:
            group_keys = self.user.get_group_public_keys(self.active_chat_id)
            keys.update(group_keys)

        return keys


    # ==================================================================
    # CHAIN STATUS PANEL
    # ==================================================================

    def _update_chain_status(self):
        if not self.active_chat_id:
            return
        chain          = self.user.get_chain(self.active_chat_id)
        valid, bad     = chain.is_valid()
        peers_online   = len(self.network.get_online_peers())

        self.lbl_blocks.configure(text=str(len(chain)))
        self.lbl_valid.configure(
            text       = "Valid ✓" if valid else f"Tampered! ({len(bad)} blocks)",
            text_color = C["success"] if valid else C["danger"]
        )
        self.lbl_peers.configure(text=str(peers_online))

        # Refresh peer list
        for w in self.peers_frame.winfo_children():
            w.destroy()

        peers = self.network.get_online_peers()
        if peers:
            self.no_peers_label = None
            for p in peers:
                ctk.CTkLabel(
                    self.peers_frame, text=f"● {p}",
                    font=FONTS["tiny"], text_color=C["success"]
                ).pack(anchor="w", padx=8, pady=2)
        else:
            ctk.CTkLabel(
                self.peers_frame, text="No peers connected",
                font=FONTS["tiny"], text_color=C["text_tertiary"]
            ).pack(pady=8)


    # ==================================================================
    # TYPING INDICATOR
    # ==================================================================

    def _on_typing(self, event=None):
        if self.active_chat_id:
            self.network.send_typing(self.active_chat_id)
            if self._typing_timer:
                self.after_cancel(self._typing_timer)
            self._typing_timer = self.after(2000, self._stop_typing)

    def _stop_typing(self):
        if self.active_chat_id:
            self.network.send_stop_typing(self.active_chat_id)

    def _show_typing(self, username, chat_id):
        if chat_id == self.active_chat_id:
            self.typing_label.configure(text=f"{username} is typing...")
            self.after(3000, lambda: self.typing_label.configure(text=""))

    def _hide_typing(self, username, chat_id):
        if chat_id == self.active_chat_id:
            self.typing_label.configure(text="")


    # ==================================================================
    # NETWORK SETUP
    # ==================================================================

    def _setup_network_callbacks(self):
        self.network.on_new_block    = self._on_new_block_received
        self.network.on_typing       = lambda u, c: self.after(0, self._show_typing, u, c)
        self.network.on_stop_typing  = lambda u, c: self.after(0, self._hide_typing, u, c)
        self.network.on_peer_online  = lambda u: self.after(0, self._on_peer_online, u)
        self.network.on_peer_offline = lambda u: self.after(0, self._on_peer_offline, u)

    def _setup_notification_callbacks(self):
        """Wire the NotificationManager callbacks to GUI update functions."""
        # When unread count changes for a chat → refresh sidebar dots
        self.notifs.on_badge_update = lambda chat_id, count: \
            self.after(0, self._refresh_sidebar)

        # When total unread changes → update bell badge number
        self.notifs.on_bell_update = lambda total: \
            self.after(0, self.bell_btn.set_count, total)

    def _start_network(self):
        self.network.start()

    def _on_new_block_received(self, block_dict):
        """Called from network thread — must schedule GUI update on main thread."""
        def _update():
            # Decrypt a short preview for the notification
            try:
                preview = self.user.read_message(block_dict)
            except Exception:
                preview = ""

            # Fire the notification (smart — won't popup if chat is open + focused)
            self.notifs.notify(block_dict, decrypted_preview=preview)

            # Update chat window if this conversation is currently open
            if block_dict.get("chat_id") == self.active_chat_id:
                self._add_message_bubble(block_dict)
                self._update_chain_status()
                self.after(50, lambda: self.messages_scroll._parent_canvas.yview_moveto(1.0))

            self._refresh_sidebar()
        self.after(0, _update)

    def _on_peer_online(self, username):
        self._refresh_sidebar()
        self._update_chain_status()

    def _on_peer_offline(self, username):
        self._refresh_sidebar()
        self._update_chain_status()


    # ==================================================================
    # NOTIFICATION TRAY TOGGLE
    # ==================================================================

    def _toggle_notif_tray(self, open_tray: bool):
        """Opens or closes the notification dropdown tray."""
        # Close any existing tray first
        if self._notif_tray:
            try:
                self._notif_tray.destroy()
            except Exception:
                pass
            self._notif_tray = None
            self.bell_btn.close_tray()

        if not open_tray:
            return

        # Calculate position — appear below the bell button
        self.update_idletasks()
        bx = self.bell_btn.winfo_rootx()
        by = self.bell_btn.winfo_rooty() + self.bell_btn.winfo_height() + 4

        # Keep tray within screen bounds
        screen_w = self.winfo_screenwidth()
        tray_w   = 320
        if bx + tray_w > screen_w:
            bx = screen_w - tray_w - 8

        from gui.notification_panel import NotifTray
        self._notif_tray = NotifTray(
            parent        = self,
            notif_manager = self.notifs,
            on_open_chat  = self._open_chat_by_id,
            x             = bx,
            y             = by
        )


    def _open_chat_by_id(self, chat_id: str):
        """Opens a conversation by chat_id — called from notification tray clicks."""
        convs = self.user.list_conversations()
        for conv in convs:
            if conv["chat_id"] == chat_id:
                self._open_conversation(conv)
                return

    def _connect_to_peer(self):
        ip   = self.peer_ip_entry.get().strip()
        port_str = self.peer_port_entry.get().strip()
        port = int(port_str) if port_str.isdigit() else 5000
        if ip:
            success = self.network.connect_to_peer(ip, port)
            if not success:
                messagebox.showwarning("ChainCrypt", f"Could not connect to {ip}:{port}")


    # ==================================================================
    # ADD CONTACT DIALOG
    # ==================================================================

    def _open_add_contact_dialog(self):
        dialog = ctk.CTkToplevel(self)
        dialog.title("Add Contact")
        dialog.geometry("340x200")
        dialog.configure(fg_color=C["bg_primary"])

        ctk.CTkLabel(dialog, text="Add Direct Message Contact",
                     font=FONTS["heading"], text_color=C["text_primary"]
                     ).pack(pady=(16, 8))

        name_entry = ctk.CTkEntry(
            dialog, placeholder_text="Their username",
            fg_color=C["bg_input"], border_color=C["border"],
            text_color=C["text_primary"], height=36
        )
        name_entry.pack(fill="x", padx=20)

        def confirm():
            name = name_entry.get().strip().lower()
            if not name:
                return
            # Create a DM chain for this contact
            chat_id = self.user.get_dm_chat_id(name)
            self.user.get_chain(chat_id)
            self._refresh_sidebar()
            dialog.destroy()

        ctk.CTkButton(
            dialog, text="Add", fg_color=C["accent"],
            hover_color=C["accent_hover"], command=confirm, height=36
        ).pack(fill="x", padx=20, pady=12)


    # ==================================================================
    # CREATE GROUP DIALOG
    # ==================================================================

    def _open_create_group_dialog(self):
        dialog = ctk.CTkToplevel(self)
        dialog.title("Create Group")
        dialog.geometry("360x260")
        dialog.configure(fg_color=C["bg_primary"])

        ctk.CTkLabel(dialog, text="Create Group Chat",
                     font=FONTS["heading"], text_color=C["text_primary"]
                     ).pack(pady=(16, 8))

        name_entry = ctk.CTkEntry(
            dialog, placeholder_text="Group name",
            fg_color=C["bg_input"], border_color=C["border"],
            text_color=C["text_primary"], height=36
        )
        name_entry.pack(fill="x", padx=20, pady=(0, 8))

        members_entry = ctk.CTkEntry(
            dialog, placeholder_text="Members (comma separated: bob, carol)",
            fg_color=C["bg_input"], border_color=C["border"],
            text_color=C["text_primary"], height=36
        )
        members_entry.pack(fill="x", padx=20)

        status = ctk.CTkLabel(dialog, text="", font=FONTS["tiny"],
                              text_color=C["danger"])
        status.pack(pady=4)

        def confirm():
            name    = name_entry.get().strip()
            members_raw = members_entry.get().strip()
            if not name or not members_raw:
                status.configure(text="Fill in all fields.")
                return
            members = [m.strip().lower() for m in members_raw.split(",")]
            group_id = name.lower().replace(" ", "_")
            self.user.create_group(group_id, name, members)
            self._refresh_sidebar()
            dialog.destroy()

        ctk.CTkButton(
            dialog, text="Create Group",
            fg_color=C["accent"], hover_color=C["accent_hover"],
            command=confirm, height=36
        ).pack(fill="x", padx=20, pady=12)


    # ==================================================================
    # CHAIN EXPLORER  &  KEY VERIFY
    # ==================================================================

    def _open_chain_explorer(self):
        if not self.active_chat_id:
            return
        from gui.chain_explorer import ChainExplorerWindow
        ChainExplorerWindow(self, self.user, self.active_chat_id)

    def _open_key_verify(self):
        if not self.active_chat_id:
            return
        from gui.key_verify import KeyVerifyWindow
        parts = self.active_chat_id.split("_")
        other = parts[2] if parts[1] == self.user.username else parts[1]
        KeyVerifyWindow(self, self.user, other)


    # ==================================================================
    # TTL TOGGLE (self-destruct timer)
    # ==================================================================

    def _toggle_ttl(self):
        self.ttl_active = not self.ttl_active
        if self.ttl_active:
            self.ttl_btn.configure(
                text=f"⏱ {self.ttl_seconds}s ON",
                fg_color=C["warning"],
                text_color="white"
            )
        else:
            self.ttl_btn.configure(
                text="⏱ Timer",
                fg_color=C["bg_tertiary"],
                text_color=C["text_secondary"]
            )


    # ==================================================================
    # EXPIRY CHECKER — runs every 30 seconds
    # ==================================================================

    def _start_expiry_checker(self):
        def _check():
            for chain in self.user.chains.values():
                chain.expire_blocks()
            if self.active_chat_id:
                self._load_messages()
            self.after(30000, _check)
        self.after(30000, _check)


    # ==================================================================
    # SEARCH
    # ==================================================================

    def _on_search(self, event=None):
        text = self.search_entry.get().strip().lower()
        self._refresh_sidebar(filter_text=text)


    # ==================================================================
    # HELPERS
    # ==================================================================

    def _build_avatar_label(self, parent, name: str, size: int = AVATAR_SIZE):
        """Creates a coloured circle with initials — like Discord/Slack avatars."""
        colours = [C["accent"], "#e84393", "#1db954", "#f59e0b", "#3b82f6", "#ef4444"]
        colour  = colours[sum(ord(c) for c in name) % len(colours)]
        initials = (name[:2]).upper()

        frame = ctk.CTkFrame(
            parent, width=size, height=size,
            fg_color=colour, corner_radius=size // 2
        )
        frame.pack_propagate(False)
        ctk.CTkLabel(
            frame, text=initials,
            font=("Segoe UI", size // 3, "bold"),
            text_color="white"
        ).place(relx=0.5, rely=0.5, anchor="center")
        return frame

    def _stat_row(self, parent, label: str, value: str):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=3)
        ctk.CTkLabel(row, text=label, font=FONTS["tiny"],
                     text_color=C["text_secondary"]).pack(side="left")
        val_label = ctk.CTkLabel(row, text=value, font=FONTS["tiny"],
                                 text_color=C["text_primary"])
        val_label.pack(side="right")
        return val_label

    def _center_window(self):
        self.update_idletasks()
        w = self.winfo_width()
        h = self.winfo_height()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")
