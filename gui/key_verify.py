# gui/key_verify.py
# Key verification window — lets users confirm each other's identity
# by comparing public key fingerprints, displayed as QR codes and
# human-readable hex strings.

import customtkinter as ctk
from gui.styles import C, FONTS, CORNER_RADIUS
from core.user import User
from core.crypto import get_key_fingerprint


class KeyVerifyWindow(ctk.CTkToplevel):

    def __init__(self, parent, user: User, contact_username: str):
        super().__init__(parent)
        self.user             = user
        self.contact_username = contact_username

        self.title(f"Verify Key — {contact_username}")
        self.geometry("440x480")
        self.configure(fg_color=C["bg_primary"])
        self.resizable(False, False)

        self._build_ui()


    def _build_ui(self):
        ctk.CTkLabel(
            self, text=f"Verify {self.contact_username}'s identity",
            font=FONTS["heading"], text_color=C["text_primary"]
        ).pack(pady=(20, 4))

        ctk.CTkLabel(
            self, text="Compare fingerprints out loud or in person.",
            font=FONTS["small"], text_color=C["text_secondary"]
        ).pack(pady=(0, 16))

        # QR code row
        qr_row = ctk.CTkFrame(self, fg_color="transparent")
        qr_row.pack(padx=24, fill="x")

        self._qr_panel(qr_row, "Your key", self.user.username,
                       self.user.get_fingerprint()).pack(side="left", expand=True, fill="x", padx=(0, 8))

        contact_pk = self.user.get_contact_public_key(self.contact_username)
        if contact_pk:
            fp = get_key_fingerprint(contact_pk)
        else:
            fp = "Key not available"

        self._qr_panel(qr_row, f"{self.contact_username}'s key",
                       self.contact_username, fp).pack(side="left", expand=True, fill="x")

        # Fingerprint comparison box
        ctk.CTkLabel(
            self, text="Key fingerprint — read aloud and compare",
            font=FONTS["small"], text_color=C["text_secondary"]
        ).pack(pady=(16, 4), padx=24, anchor="w")

        fp_frame = ctk.CTkFrame(
            self, fg_color=C["bg_secondary"],
            corner_radius=8
        )
        fp_frame.pack(fill="x", padx=24)

        if contact_pk:
            ctk.CTkLabel(
                fp_frame, text=fp,
                font=FONTS["mono"], text_color=C["text_primary"],
                justify="left"
            ).pack(padx=14, pady=12)
        else:
            ctk.CTkLabel(
                fp_frame,
                text="Contact's public key not found.\nAsk them to share it or connect first.",
                font=FONTS["small"], text_color=C["warning"]
            ).pack(padx=14, pady=12)

        # Action buttons
        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=24, pady=16)

        ctk.CTkButton(
            btns, text="Mark as verified ✓",
            font=FONTS["body"], height=40,
            fg_color=C["success"], hover_color="#17a844",
            text_color="white",
            command=self._mark_verified
        ).pack(side="left", expand=True, fill="x", padx=(0, 8))

        ctk.CTkButton(
            btns, text="Key mismatch",
            font=FONTS["body"], height=40,
            fg_color="transparent",
            border_width=1, border_color=C["danger"],
            text_color=C["danger"],
            hover_color=C["bg_tertiary"],
            command=self.destroy
        ).pack(side="left", expand=True, fill="x")


    def _qr_panel(self, parent, title: str, name: str, fingerprint: str):
        """Creates a card with a name label, QR placeholder, and fingerprint snippet."""
        frame = ctk.CTkFrame(
            parent, fg_color=C["bg_secondary"],
            corner_radius=10
        )

        ctk.CTkLabel(
            frame, text=title,
            font=FONTS["tiny"], text_color=C["text_secondary"]
        ).pack(pady=(10, 4))

        # QR code — generated with qrcode library if available, else placeholder
        qr_widget = self._make_qr(frame, fingerprint)
        qr_widget.pack(padx=10, pady=4)

        ctk.CTkLabel(
            frame, text=f"{name}\n{fingerprint[:16]}...",
            font=FONTS["mono_sm"], text_color=C["text_tertiary"],
            justify="center"
        ).pack(pady=(4, 10))

        return frame


    def _make_qr(self, parent, data: str):
        """
        Tries to generate a real QR code image using the qrcode library.
        Falls back to a text placeholder if qrcode is not installed.
        """
        try:
            import qrcode
            from PIL import Image, ImageTk
            import io

            qr = qrcode.QRCode(version=2, box_size=3, border=2)
            qr.add_data(data)
            qr.make(fit=True)
            img = qr.make_image(fill_color="white", back_color="#16213e")

            # Resize to 120x120
            img = img.resize((120, 120), Image.NEAREST)
            photo = ImageTk.PhotoImage(img)

            label = ctk.CTkLabel(parent, image=photo, text="")
            label.image = photo   # keep reference
            return label

        except ImportError:
            # qrcode not installed — show placeholder
            return ctk.CTkFrame(
                parent, width=120, height=120,
                fg_color=C["bg_tertiary"], corner_radius=6
            )


    def _mark_verified(self):
        self.user.mark_verified(self.contact_username)
        ctk.CTkLabel(
            self, text=f"✓ {self.contact_username} marked as verified",
            font=FONTS["small"], text_color=C["success"]
        ).pack(pady=4)
        self.after(1500, self.destroy)


    def _center(self):
        self.update_idletasks()
        w, h = self.winfo_width(), self.winfo_height()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")
