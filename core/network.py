# core/network.py
# Handles all P2P network communication in ChainCrypt.
#
# Each ChainCrypt instance runs a small TCP server on a port (default 5000).
# When Alice sends a message, her app connects to Bob's port and sends the
# new block as JSON. Bob's server receives it, validates it, and adds it
# to his local chain.
#
# This module uses Python's built-in socket + threading libraries — no
# external dependencies needed.

import socket
import threading
import json


# Message types — every network message has a "type" field
MSG_NEW_BLOCK    = "new_block"      # A new message block to add to a chain
MSG_PENDING      = "pending"        # Delivering queued messages to a reconnected peer
MSG_TYPING       = "typing"         # "X is typing..." notification
MSG_STOP_TYPING  = "stop_typing"
MSG_HANDSHAKE    = "handshake"      # Initial connection — exchange usernames + public keys
MSG_ONLINE       = "online"         # Peer came online
MSG_OFFLINE      = "offline"        # Peer going offline


class NetworkManager:

    def __init__(self, user, port: int = 5000):
        """
        user : the User object (so we can access keys and add blocks)
        port : the TCP port this instance listens on
        """
        self.user     = user
        self.port     = port
        self.running  = False

        # Connected peers: {username: {"ip": ..., "port": ..., "socket": ...}}
        self.peers    = {}

        # Callbacks — the GUI registers these to react to network events
        # e.g. self.on_new_block = lambda block_dict: update_chat_window(block_dict)
        self.on_new_block   = None   # called when a new block arrives
        self.on_typing      = None   # called when a peer starts typing
        self.on_stop_typing = None   # called when a peer stops typing
        self.on_peer_online = None   # called when a peer connects
        self.on_peer_offline= None   # called when a peer disconnects

        # Server socket (listens for incoming connections)
        self._server_socket = None
        self._server_thread = None


    # ------------------------------------------------------------------
    # START / STOP
    # ------------------------------------------------------------------
    def start(self):
        """Starts the TCP server in a background thread."""
        self.running = True
        self._server_thread = threading.Thread(
            target=self._run_server, daemon=True
        )
        self._server_thread.start()
        print(f"[Network] Listening on port {self.port}")


    def stop(self):
        """Shuts down the server and disconnects all peers."""
        self.running = False
        self.broadcast({"type": MSG_OFFLINE, "username": self.user.username})
        if self._server_socket:
            try:
                self._server_socket.close()
            except Exception:
                pass


    # ------------------------------------------------------------------
    # SERVER — listens for incoming connections
    # ------------------------------------------------------------------
    def _run_server(self):
        self._server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self._server_socket.bind(("0.0.0.0", self.port))
            self._server_socket.listen(10)
            while self.running:
                try:
                    conn, addr = self._server_socket.accept()
                    # Handle each connection in its own thread
                    t = threading.Thread(
                        target=self._handle_connection,
                        args=(conn, addr),
                        daemon=True
                    )
                    t.start()
                except OSError:
                    break
        except Exception as e:
            print(f"[Network] Server error: {e}")


    def _handle_connection(self, conn, addr):
        """Handles one incoming connection — reads messages until disconnected."""
        try:
            buffer = b""
            while self.running:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                buffer += chunk
                # Messages are newline-delimited JSON
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    try:
                        message = json.loads(line.decode())
                        self._handle_message(message, conn)
                    except json.JSONDecodeError:
                        pass
        except Exception:
            pass
        finally:
            conn.close()


    def _handle_message(self, message: dict, conn):
        """Routes an incoming message to the correct handler based on type."""
        msg_type = message.get("type")

        if msg_type == MSG_HANDSHAKE:
            self._handle_handshake(message, conn)

        elif msg_type == MSG_NEW_BLOCK:
            self._handle_new_block(message)

        elif msg_type == MSG_PENDING:
            # Batch of pending blocks being delivered
            for block_dict in message.get("blocks", []):
                self._handle_new_block({"block": block_dict})

        elif msg_type == MSG_TYPING:
            if self.on_typing:
                self.on_typing(message.get("username"), message.get("chat_id"))

        elif msg_type == MSG_STOP_TYPING:
            if self.on_stop_typing:
                self.on_stop_typing(message.get("username"), message.get("chat_id"))

        elif msg_type == MSG_OFFLINE:
            username = message.get("username")
            if username in self.peers:
                del self.peers[username]
            if self.on_peer_offline:
                self.on_peer_offline(username)


    def _handle_handshake(self, message: dict, conn):
        """
        When a peer connects, they send a handshake with their username
        and public key. We store them as a contact if not already known.
        """
        username   = message.get("username")
        pub_key_str= message.get("public_key")
        ip         = message.get("ip", "")
        port       = message.get("port", 5000)

        if username and pub_key_str:
            from core.crypto import string_to_public_key
            pub_key = string_to_public_key(pub_key_str)
            self.user.add_contact(username, pub_key, ip, port)
            self.peers[username] = {"ip": ip, "port": port, "socket": conn}

            if self.on_peer_online:
                self.on_peer_online(username)

            # Deliver any pending messages for them
            self._deliver_pending(username)


    def _handle_new_block(self, message: dict):
        """
        Receives a new block from a peer, validates it, and adds it
        to the appropriate local chain.
        """
        from core.block import Block
        block_dict = message.get("block")
        if not block_dict:
            return

        try:
            block    = Block.from_dict(block_dict)
            chat_id  = block.chat_id
            chain    = self.user.get_chain(chat_id)

            # Only add if this block index doesn't already exist
            if block.index >= len(chain):
                # Validate it links correctly to our last block
                if block.previous_hash == chain.last_block.hash:
                    chain.chain.append(block)
                    chain.save()
                    if self.on_new_block:
                        self.on_new_block(block_dict)
        except Exception as e:
            print(f"[Network] Error adding block: {e}")


    # ------------------------------------------------------------------
    # CLIENT — sending messages to peers
    # ------------------------------------------------------------------
    def connect_to_peer(self, ip: str, port: int) -> bool:
        """
        Connects to a peer and performs the handshake.
        Returns True if connection succeeded.
        """
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(5)
            sock.connect((ip, port))
            sock.settimeout(None)

            # Send our handshake
            handshake = {
                "type"      : MSG_HANDSHAKE,
                "username"  : self.user.username,
                "public_key": self.user.get_public_key_string(),
                "ip"        : self._get_local_ip(),
                "port"      : self.port
            }
            self._send_to_socket(sock, handshake)

            # Listen for responses in a thread
            t = threading.Thread(
                target=self._handle_connection,
                args=(sock, (ip, port)),
                daemon=True
            )
            t.start()
            return True
        except Exception as e:
            print(f"[Network] Could not connect to {ip}:{port} — {e}")
            return False


    def send_block_to_peer(self, username: str, block_dict: dict) -> bool:
        """
        Sends a new block to a specific connected peer.
        If they're offline, queues it in pending.json.
        """
        if username not in self.peers:
            self.user.queue_pending(username, block_dict)
            return False

        message = {"type": MSG_NEW_BLOCK, "block": block_dict}
        sock = self.peers[username].get("socket")
        if sock:
            return self._send_to_socket(sock, message)

        # Try reconnecting
        peer = self.peers[username]
        connected = self.connect_to_peer(peer["ip"], peer["port"])
        if connected:
            return self._send_to_socket(self.peers[username]["socket"], message)

        self.user.queue_pending(username, block_dict)
        return False


    def broadcast(self, message: dict):
        """Sends a message to ALL connected peers."""
        dead_peers = []
        for username, peer in self.peers.items():
            sock = peer.get("socket")
            if sock:
                success = self._send_to_socket(sock, message)
                if not success:
                    dead_peers.append(username)
        for u in dead_peers:
            del self.peers[u]


    def broadcast_block(self, block_dict: dict, exclude: str = None):
        """
        Broadcasts a new block to all peers except the sender.
        Used when a message is sent in a group chat.
        """
        message = {"type": MSG_NEW_BLOCK, "block": block_dict}
        for username, peer in list(self.peers.items()):
            if username == exclude:
                continue
            sock = peer.get("socket")
            if sock:
                success = self._send_to_socket(sock, message)
                if not success:
                    self.user.queue_pending(username, block_dict)


    def send_typing(self, chat_id: str):
        self.broadcast({
            "type"    : MSG_TYPING,
            "username": self.user.username,
            "chat_id" : chat_id
        })

    def send_stop_typing(self, chat_id: str):
        self.broadcast({
            "type"    : MSG_STOP_TYPING,
            "username": self.user.username,
            "chat_id" : chat_id
        })


    # ------------------------------------------------------------------
    # PENDING DELIVERY
    # ------------------------------------------------------------------
    def _deliver_pending(self, username: str):
        """
        When a peer reconnects, send them any messages that arrived
        while they were offline.
        """
        pending = self.user.get_pending()
        to_send = [p for p in pending if p["to"] == username]
        if not to_send:
            return

        blocks  = [p["block"] for p in to_send]
        message = {"type": MSG_PENDING, "blocks": blocks}
        sock    = self.peers.get(username, {}).get("socket")
        if sock:
            self._send_to_socket(sock, message)
            self.user.clear_pending_for(username)


    # ------------------------------------------------------------------
    # HELPERS
    # ------------------------------------------------------------------
    def _send_to_socket(self, sock, message: dict) -> bool:
        """
        Sends a JSON message over a socket.
        Messages are newline-delimited so the receiver knows where one ends.
        Returns True on success, False on failure.
        """
        try:
            data = json.dumps(message).encode() + b"\n"
            sock.sendall(data)
            return True
        except Exception:
            return False

    def _get_local_ip(self) -> str:
        """Gets this machine's local IP address."""
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except Exception:
            return "127.0.0.1"

    def get_online_peers(self) -> list:
        return list(self.peers.keys())

    def is_peer_online(self, username: str) -> bool:
        return username in self.peers
