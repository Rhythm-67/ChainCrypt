# main.py
# Entry point for ChainCrypt.
# Run this file to start the application:
#   python main.py
#
# Flow:
#   1. Show LoginWindow
#   2. User enters username + passphrase → keys generated or loaded
#   3. Switch to ChatWindow with the authenticated User object

import sys
import os

# Make sure Python can find our modules
sys.path.insert(0, os.path.dirname(__file__))

from gui.styles import apply_ctk_theme, set_theme
from gui.login_window import LoginWindow
from core.user import User


def launch_chat(user: User):
    """
    Called by LoginWindow after successful login.
    Destroys the login window and opens the main chat window.
    """
    from gui.chat_window import ChatWindow

    # Apply saved theme preference
    settings = user.get_settings()
    theme    = settings.get("theme", "dark")
    set_theme(theme)

    chat = ChatWindow(user)
    chat.mainloop()


def main():
    # Apply theme before creating any windows
    apply_ctk_theme()

    # Show login window
    # on_login_success will be called with the User object
    login = LoginWindow(on_login_success=launch_chat)
    login.mainloop()


if __name__ == "__main__":
    main()
