# core/notifications.py
# The NotificationManager handles all notification logic for ChainCrypt.
#
# Three notification channels:
#   1. OS system notification  — native popup (Windows/macOS/Linux) via plyer
#   2. In-app badge            — bell icon counter + sidebar unread dots
#   3. Sound alert             — soft chime using platform audio APIs
#
# Smart rules:
#   - If the correct chat is already open and the window is focused → no popup
#   - If app is minimised or another chat is open → OS popup + badge
#   - If Do Not Disturb is enabled → silence everything
#   - Mentions (@username) always trigger a popup regardless of focus

import os
import threading
import platform
from datetime import datetime


class NotificationManager:

    def __init__(self, username: str):
        self.username     = username
        self.dnd          = False          # Do Not Disturb toggle
        self.sound_on     = True           # Sound toggle

        # Unread counts per chat_id — {chat_id: int}
        self._unread      = {}

        # Callbacks registered by the GUI
        # on_badge_update(chat_id, count) → update sidebar dot
        # on_bell_update(total_unread)    → update bell icon number
        self.on_badge_update = None
        self.on_bell_update  = None

        # Current state from the GUI
        self._active_chat_id  = None   # which chat is open
        self._window_focused  = True   # is the app window in foreground

        # Check if plyer is available (OS notifications)
        self._plyer_available = self._check_plyer()

        # Notification history (last 50)
        self._history = []


    # ------------------------------------------------------------------
    # MAIN ENTRY POINT
    # Called by chat_window.py whenever a new block arrives
    # ------------------------------------------------------------------
    def notify(self, block_dict: dict, decrypted_preview: str = ""):
        """
        Decides whether and how to notify the user about a new message.

        block_dict       : the full block dict from the blockchain
        decrypted_preview: first ~40 chars of the decrypted message (optional)
                           pass "" if you don't want to decrypt for preview
        """
        if self.dnd:
            return   # Do Not Disturb — silence everything

        sender    = block_dict.get("sender", "Someone")
        chat_id   = block_dict.get("chat_id", "")
        chat_type = block_dict.get("chat_type", "dm")

        # Don't notify for our own messages
        if sender == self.username:
            return

        # Don't notify for genesis or system blocks
        if sender in ("system", "genesis"):
            return

        # Build notification text
        title   = f"ChainCrypt — {sender}"
        preview = decrypted_preview[:50] if decrypted_preview else "New encrypted message"
        if len(decrypted_preview) > 50:
            preview += "..."

        # Is this a mention? (@username in message)
        is_mention = f"@{self.username}" in decrypted_preview

        # Log to history
        self._history.append({
            "time"    : datetime.now().strftime("%H:%M"),
            "sender"  : sender,
            "chat_id" : chat_id,
            "preview" : preview
        })
        if len(self._history) > 50:
            self._history.pop(0)

        # Always update badge count
        self._increment_unread(chat_id)

        # Decide OS popup + sound
        should_popup = (
            not self._window_focused           # app in background
            or chat_id != self._active_chat_id  # different chat open
            or is_mention                       # always popup for mentions
        )

        if should_popup:
            # Show OS notification in a thread so it never blocks the GUI
            threading.Thread(
                target=self._send_os_notification,
                args=(title, preview, chat_id),
                daemon=True
            ).start()

            if self.sound_on:
                threading.Thread(
                    target=self._play_sound,
                    daemon=True
                ).start()


    # ------------------------------------------------------------------
    # OS NOTIFICATION
    # ------------------------------------------------------------------
    def _send_os_notification(self, title: str, message: str, chat_id: str):
        """
        Sends a native OS notification using plyer.
        Falls back to a simple print if plyer is not installed.
        """
        if self._plyer_available:
            try:
                from plyer import notification
                notification.notify(
                    title       = title,
                    message     = message,
                    app_name    = "ChainCrypt",
                    app_icon    = self._get_icon_path(),
                    timeout     = 5,           # seconds before auto-dismiss
                )
            except Exception as e:
                print(f"[Notification] OS popup failed: {e}")
        else:
            # Fallback — just print to terminal
            print(f"\n🔔 {title}: {message}\n")


    # ------------------------------------------------------------------
    # SOUND
    # ------------------------------------------------------------------
    def _play_sound(self):
        """
        Plays a soft notification chime.
        Uses platform-specific APIs — no external audio library needed
        for Windows/macOS. Linux uses a simple beep fallback.
        """
        system = platform.system()
        try:
            if system == "Windows":
                import winsound
                # Frequency 880Hz, duration 120ms — soft and unobtrusive
                winsound.Beep(880, 120)

            elif system == "Darwin":   # macOS
                os.system("afplay /System/Library/Sounds/Tink.aiff 2>/dev/null")

            else:   # Linux
                # Try paplay (PulseAudio), fall back to terminal bell
                result = os.system("paplay /usr/share/sounds/freedesktop/stereo/message.oga 2>/dev/null")
                if result != 0:
                    print("\a", end="", flush=True)   # terminal bell

        except Exception:
            pass   # Sound is optional — never crash for this


    # ------------------------------------------------------------------
    # UNREAD BADGE TRACKING
    # ------------------------------------------------------------------
    def _increment_unread(self, chat_id: str):
        """Increments unread count for a chat and fires GUI callbacks."""
        self._unread[chat_id] = self._unread.get(chat_id, 0) + 1

        # Tell the sidebar to update this conversation's dot
        if self.on_badge_update:
            self.on_badge_update(chat_id, self._unread[chat_id])

        # Tell the bell icon to update its total count
        if self.on_bell_update:
            self.on_bell_update(self.get_total_unread())


    def mark_read(self, chat_id: str):
        """
        Called when the user opens a conversation.
        Clears the unread count for that chat.
        """
        if chat_id in self._unread:
            del self._unread[chat_id]

        if self.on_badge_update:
            self.on_badge_update(chat_id, 0)

        if self.on_bell_update:
            self.on_bell_update(self.get_total_unread())


    def mark_all_read(self):
        """Clears all unread counts."""
        self._unread.clear()
        if self.on_bell_update:
            self.on_bell_update(0)


    def get_unread(self, chat_id: str) -> int:
        return self._unread.get(chat_id, 0)


    def get_total_unread(self) -> int:
        return sum(self._unread.values())


    def get_all_unread(self) -> dict:
        return dict(self._unread)


    # ------------------------------------------------------------------
    # STATE UPDATES — called by the GUI
    # ------------------------------------------------------------------
    def set_active_chat(self, chat_id: str):
        """Called when user opens a conversation."""
        self._active_chat_id = chat_id
        self.mark_read(chat_id)


    def set_window_focused(self, focused: bool):
        """Called when the app window gains/loses focus."""
        self._window_focused = focused


    def set_dnd(self, enabled: bool):
        """Toggle Do Not Disturb."""
        self.dnd = enabled


    def set_sound(self, enabled: bool):
        self.sound_on = enabled


    # ------------------------------------------------------------------
    # NOTIFICATION HISTORY
    # ------------------------------------------------------------------
    def get_history(self) -> list:
        """Returns recent notification history, newest first."""
        return list(reversed(self._history))


    def clear_history(self):
        self._history.clear()


    # ------------------------------------------------------------------
    # HELPERS
    # ------------------------------------------------------------------
    def _check_plyer(self) -> bool:
        """Returns True if plyer is installed and usable."""
        try:
            import plyer
            return True
        except ImportError:
            return False


    def _get_icon_path(self) -> str:
        """
        Returns path to the app icon for OS notifications.
        Returns empty string if no icon file found — plyer handles this gracefully.
        """
        candidates = [
            os.path.join("assets", "icon.ico"),    # Windows
            os.path.join("assets", "icon.png"),    # macOS / Linux
        ]
        for path in candidates:
            if os.path.exists(path):
                return os.path.abspath(path)
        return ""
