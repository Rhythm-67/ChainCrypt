# gui/chain_explorer.py
# The chain explorer is ChainCrypt's showstopper feature.
# It displays every block in a conversation's chain, validates each one,
# and highlights tampered blocks in red. You can also simulate tampering
# to demonstrate the detection live.

import customtkinter as ctk
from gui.styles import C, FONTS, CORNER_RADIUS
from core.user import User


class ChainExplorerWindow(ctk.CTkToplevel):

    def __init__(self, parent, user: User, chat_id: str):
        super().__init__(parent)
        self.user    = user
        self.chat_id = chat_id
        self.chain   = user.get_chain(chat_id)

        self.title(f"Chain Explorer — {chat_id}")
        self.geometry("720x600")
        self.configure(fg_color=C["bg_primary"])

        self._build_ui()
        self._load_blocks()


    def _build_ui(self):
        # Header
        header = ctk.CTkFrame(self, fg_color=C["bg_secondary"], corner_radius=0)
        header.pack(fill="x")

        ctk.CTkLabel(
            header, text="Chain Explorer",
            font=FONTS["heading"], text_color=C["text_primary"]
        ).pack(side="left", padx=16, pady=12)

        ctk.CTkButton(
            header, text="Re-validate all",
            font=FONTS["tiny"], width=110, height=28,
            fg_color=C["bg_tertiary"], hover_color=C["accent"],
            text_color=C["text_secondary"],
            command=self._load_blocks
        ).pack(side="right", padx=6, pady=12)

        ctk.CTkButton(
            header, text="Simulate tamper",
            font=FONTS["tiny"], width=110, height=28,
            fg_color=C["bg_tertiary"], hover_color=C["danger"],
            text_color=C["danger"],
            command=self._simulate_tamper
        ).pack(side="right", padx=0, pady=12)

        # Stats row
        self.stats_frame = ctk.CTkFrame(self, fg_color=C["bg_tertiary"], corner_radius=0)
        self.stats_frame.pack(fill="x")

        self.lbl_total   = self._stat(self.stats_frame, "Total blocks", "0")
        self.lbl_valid   = self._stat(self.stats_frame, "Valid", "0", C["success"])
        self.lbl_tampered= self._stat(self.stats_frame, "Tampered", "0", C["danger"])
        self.lbl_expired = self._stat(self.stats_frame, "Expired", "0", C["text_tertiary"])

        # Scrollable block list
        self.scroll = ctk.CTkScrollableFrame(
            self, fg_color=C["bg_primary"],
            scrollbar_button_color=C["border"]
        )
        self.scroll.pack(fill="both", expand=True, padx=0, pady=0)


    def _load_blocks(self):
        # Clear list
        for w in self.scroll.winfo_children():
            w.destroy()

        blocks   = self.chain.get_all_blocks_for_explorer()
        total    = len(blocks)
        tampered = sum(1 for b in blocks if b["tampered"])
        expired  = sum(1 for b in blocks if b["expired"])
        valid    = total - tampered

        self.lbl_total.configure(text=str(total))
        self.lbl_valid.configure(text=str(valid))
        self.lbl_tampered.configure(text=str(tampered))
        self.lbl_expired.configure(text=str(expired))

        for block_dict in blocks:
            self._block_card(block_dict)


    def _block_card(self, block_dict: dict):
        tampered = block_dict.get("tampered", False)
        expired  = block_dict.get("expired", False)

        # Choose border and background based on state
        if tampered:
            border_color = C["danger"]
            bg_color     = "#2a0a0a"
            index_color  = C["danger"]
        elif expired:
            border_color = C["border"]
            bg_color     = C["bg_secondary"]
            index_color  = C["text_tertiary"]
        else:
            border_color = C["border"]
            bg_color     = C["bg_secondary"]
            index_color  = C["accent"]

        card = ctk.CTkFrame(
            self.scroll,
            fg_color     = bg_color,
            corner_radius= 10,
            border_width = 2 if tampered else 1,
            border_color = border_color
        )
        card.pack(fill="x", padx=12, pady=4)

        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=10)

        # Block index badge
        idx_frame = ctk.CTkFrame(
            row, width=52, height=52,
            fg_color=C["bg_tertiary"], corner_radius=8
        )
        idx_frame.pack(side="left", padx=(0, 12))
        idx_frame.pack_propagate(False)

        ctk.CTkLabel(
            idx_frame, text="Block",
            font=FONTS["tiny"], text_color=C["text_tertiary"]
        ).place(relx=0.5, rely=0.35, anchor="center")
        ctk.CTkLabel(
            idx_frame, text=str(block_dict["index"]),
            font=FONTS["heading"], text_color=index_color
        ).place(relx=0.5, rely=0.68, anchor="center")

        # Block info
        info = ctk.CTkFrame(row, fg_color="transparent")
        info.pack(side="left", fill="x", expand=True)

        sender_text = f"{block_dict['sender']} → {block_dict['chat_id']}"
        if tampered:
            sender_text += "  ⚠ HASH MISMATCH"
        elif expired:
            sender_text += "  [payload expired]"

        ctk.CTkLabel(
            info, text=sender_text,
            font=FONTS["small"],
            text_color=C["danger"] if tampered else C["text_primary"],
            anchor="w"
        ).pack(fill="x")

        ctk.CTkLabel(
            info,
            text=f"Hash:  {block_dict['hash'][:32]}...",
            font=FONTS["mono_sm"],
            text_color=C["text_tertiary"],
            anchor="w"
        ).pack(fill="x")

        ctk.CTkLabel(
            info,
            text=f"Prev:  {block_dict['previous_hash'][:32]}...",
            font=FONTS["mono_sm"],
            text_color=C["text_tertiary"] if not tampered else C["danger"],
            anchor="w"
        ).pack(fill="x")

        ctk.CTkLabel(
            info,
            text=block_dict["timestamp"],
            font=FONTS["tiny"],
            text_color=C["text_tertiary"],
            anchor="w"
        ).pack(fill="x")

        # Status badge
        if tampered:
            badge_text  = "tampered"
            badge_color = C["danger"]
        elif expired:
            badge_text  = "expired"
            badge_color = C["text_tertiary"]
        elif block_dict["index"] == 0:
            badge_text  = "genesis"
            badge_color = C["text_secondary"]
        else:
            badge_text  = "valid"
            badge_color = C["success"]

        ctk.CTkLabel(
            row, text=badge_text,
            font=FONTS["tiny"],
            text_color=badge_color,
            width=60
        ).pack(side="right", padx=4)


    def _simulate_tamper(self):
        """
        Directly edits a block's data in the JSON file to simulate tampering.
        Used to demonstrate that ChainCrypt detects it immediately.
        """
        import json, os

        if len(self.chain) < 2:
            ctk.CTkMessagebox = None
            return

        # Pick the second block (index 1)
        target = self.chain.chain[1]
        target.encrypted_data = "[TAMPERED BY DEMO]"
        # DO NOT recalculate hash — that's the whole point
        # The stored hash no longer matches the data
        self.chain.save()
        self._load_blocks()


    def _stat(self, parent, label: str, value: str, color=None):
        frame = ctk.CTkFrame(parent, fg_color="transparent")
        frame.pack(side="left", expand=True, padx=12, pady=8)

        ctk.CTkLabel(
            frame, text=label,
            font=FONTS["tiny"], text_color=C["text_secondary"]
        ).pack()

        val = ctk.CTkLabel(
            frame, text=value,
            font=FONTS["heading"],
            text_color=color or C["text_primary"]
        )
        val.pack()
        return val
