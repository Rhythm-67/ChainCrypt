# core/block.py
# A Block is one message sealed into the chain.
# Once created, its hash locks all the data inside.
# Any change to the data will change the hash — tampering detected.

import hashlib
import json
from datetime import datetime


class Block:

    def __init__(self, index, sender, chat_id, chat_type,
                 encrypted_data, encrypted_keys,
                 signature, previous_hash, timestamp=None,
                 ttl=None):
        # --- Metadata ---
        self.index          = index
        # Use provided timestamp (loading from file) or generate now (new block)
        self.timestamp      = timestamp or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.sender         = sender
        self.chat_id        = chat_id        # e.g. "alice_bob" or "devteam"
        self.chat_type      = chat_type      # "dm" or "group"

        # --- Crypto payload ---
        self.encrypted_data = encrypted_data # AES-encrypted message ciphertext
        self.encrypted_keys = encrypted_keys # {} for DM, {"bob": "...", "carol": "..."} for group
        self.signature      = signature      # sender's RSA signature over the encrypted_data

        # --- Chain links ---
        self.previous_hash  = previous_hash  # hash of the block before this one

        # --- Optional self-destruct timer (seconds, None = never expires) ---
        self.ttl            = ttl

        # Hash is computed last — after all fields are set
        self.hash           = self.calculate_hash()


    # ------------------------------------------------------------------
    # calculate_hash
    # Converts all block fields into a sorted JSON string, then runs
    # SHA-256 on it. sort_keys=True ensures the same data always produces
    # the same string regardless of Python's dict ordering.
    # ------------------------------------------------------------------
    def calculate_hash(self):
        block_string = json.dumps({
            "index"          : self.index,
            "timestamp"      : self.timestamp,
            "sender"         : self.sender,
            "chat_id"        : self.chat_id,
            "chat_type"      : self.chat_type,
            "encrypted_data" : self.encrypted_data,
            "encrypted_keys" : self.encrypted_keys,
            "signature"      : self.signature,
            "previous_hash"  : self.previous_hash,
            "ttl"            : self.ttl
        }, sort_keys=True)
        return hashlib.sha256(block_string.encode()).hexdigest()


    # ------------------------------------------------------------------
    # to_dict
    # Converts this Block object into a plain Python dict so it can be
    # saved to a JSON file. The saved hash is the original one at creation.
    # ------------------------------------------------------------------
    def to_dict(self):
        return {
            "index"          : self.index,
            "timestamp"      : self.timestamp,
            "sender"         : self.sender,
            "chat_id"        : self.chat_id,
            "chat_type"      : self.chat_type,
            "encrypted_data" : self.encrypted_data,
            "encrypted_keys" : self.encrypted_keys,
            "signature"      : self.signature,
            "previous_hash"  : self.previous_hash,
            "ttl"            : self.ttl,
            "hash"           : self.hash
        }


    # ------------------------------------------------------------------
    # from_dict  (classmethod = second constructor, called on the class)
    # Rebuilds a Block object from a dict loaded from a JSON file.
    # We restore the saved hash rather than recalculating — this lets
    # blockchain.py compare stored vs recomputed to detect tampering.
    # ------------------------------------------------------------------
    @classmethod
    def from_dict(cls, data):
        block = cls(
            index          = data["index"],
            sender         = data["sender"],
            chat_id        = data["chat_id"],
            chat_type      = data["chat_type"],
            encrypted_data = data["encrypted_data"],
            encrypted_keys = data.get("encrypted_keys", {}),
            signature      = data["signature"],
            previous_hash  = data["previous_hash"],
            timestamp      = data["timestamp"],
            ttl            = data.get("ttl", None)
        )
        # Restore the original hash — NOT recalculated
        block.hash = data["hash"]
        return block


    # ------------------------------------------------------------------
    # is_valid
    # Recomputes the hash from current data and compares to stored hash.
    # True  = data untouched since creation
    # False = data was modified after creation (tampered)
    # ------------------------------------------------------------------
    def is_valid(self):
        return self.hash == self.calculate_hash()


    # ------------------------------------------------------------------
    # is_expired
    # Checks if this block's self-destruct timer has passed.
    # ttl is stored as a Unix timestamp (float) representing expiry time.
    # ------------------------------------------------------------------
    def is_expired(self):
        if self.ttl is None:
            return False
        import time
        return time.time() > self.ttl


    # ------------------------------------------------------------------
    # wipe_payload
    # Called when a block expires. Clears the message data but keeps
    # the block in the chain so the hash chain remains intact.
    # ------------------------------------------------------------------
    def wipe_payload(self):
        self.encrypted_data = "[EXPIRED]"
        self.encrypted_keys = {}
        # Note: we do NOT recalculate hash here — the block header
        # stays as proof the conversation happened, payload is gone


    def __repr__(self):
        return (f"Block(index={self.index}, sender={self.sender}, "
                f"chat_id={self.chat_id}, hash={self.hash[:10]}...)")
