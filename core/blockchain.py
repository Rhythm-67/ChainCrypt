# core/blockchain.py
# The Blockchain holds all blocks for ONE conversation (DM or group).
# Each conversation has its own Blockchain object backed by its own JSON file.
#
# Responsibilities:
#   - Add new blocks
#   - Save the chain to  data/<user>/chain_<chat_id>.json
#   - Load the chain from that file on startup
#   - Validate the entire chain (detect tampering)
#   - Expire self-destruct blocks

import json
import os
from core.block import Block


class Blockchain:

    GENESIS_HASH = "0" * 64   # The "previous hash" for the very first block


    def __init__(self, chat_id, data_dir):
        """
        chat_id  : e.g. "alice_bob" or "devteam"
        data_dir : path to this user's data folder e.g. "data/alice"
        """
        self.chat_id  = chat_id
        self.data_dir = data_dir
        self.chain    = []       # list of Block objects, index 0 = genesis

        # Where this chain lives on disk
        self.filepath = os.path.join(data_dir, f"chain_{chat_id}.json")

        # Load from file if it exists, otherwise create genesis block
        if os.path.exists(self.filepath):
            self.load()
        else:
            self._create_genesis_block()


    # ------------------------------------------------------------------
    # _create_genesis_block
    # Every chain must start somewhere. The genesis block is block 0.
    # It has no real message — it just anchors the chain with a known
    # starting hash so block 1's previous_hash has something to point to.
    # ------------------------------------------------------------------
    def _create_genesis_block(self):
        genesis = Block(
            index          = 0,
            sender         = "system",
            chat_id        = self.chat_id,
            chat_type      = "genesis",
            encrypted_data = "GENESIS BLOCK",
            encrypted_keys = {},
            signature      = "0",
            previous_hash  = self.GENESIS_HASH
        )
        self.chain.append(genesis)
        self.save()


    # ------------------------------------------------------------------
    # last_block
    # Convenience property — returns the most recent block in the chain.
    # New blocks will point to this block's hash as their previous_hash.
    # ------------------------------------------------------------------
    @property
    def last_block(self):
        return self.chain[-1]


    # ------------------------------------------------------------------
    # add_block
    # Creates a new Block from the given data and appends it to the chain.
    # The new block automatically links to the last block via previous_hash.
    # Returns the newly created block.
    # ------------------------------------------------------------------
    def add_block(self, sender, chat_type, encrypted_data,
                  encrypted_keys=None, signature="", ttl=None):

        new_block = Block(
            index          = len(self.chain),
            sender         = sender,
            chat_id        = self.chat_id,
            chat_type      = chat_type,
            encrypted_data = encrypted_data,
            encrypted_keys = encrypted_keys or {},
            signature      = signature,
            previous_hash  = self.last_block.hash,
            ttl            = ttl
        )
        self.chain.append(new_block)
        self.save()
        return new_block


    # ------------------------------------------------------------------
    # is_valid
    # Walks through every block and checks two things:
    #   1. The block's own hash matches a fresh recalculation (not tampered)
    #   2. The block's previous_hash matches the actual previous block's hash
    #      (chain not broken)
    # Returns (True, []) if everything is fine.
    # Returns (False, [list of bad block indices]) if tampering found.
    # ------------------------------------------------------------------
    def is_valid(self):
        bad_blocks = []

        for i in range(1, len(self.chain)):
            current  = self.chain[i]
            previous = self.chain[i - 1]

            # Check 1: block's own data is untampered
            if not current.is_valid():
                bad_blocks.append(i)
                continue

            # Check 2: this block correctly points to the previous one
            if current.previous_hash != previous.hash:
                bad_blocks.append(i)

        return (len(bad_blocks) == 0), bad_blocks


    # ------------------------------------------------------------------
    # save
    # Serialises the entire chain to a JSON file.
    # Each block becomes a dict via block.to_dict().
    # indent=2 makes the file human-readable when opened in a text editor.
    # ------------------------------------------------------------------
    def save(self):
        os.makedirs(self.data_dir, exist_ok=True)
        data = [block.to_dict() for block in self.chain]
        with open(self.filepath, "w") as f:
            json.dump(data, f, indent=2)


    # ------------------------------------------------------------------
    # load
    # Reads the JSON file and reconstructs Block objects via from_dict.
    # This is called on startup when a chain file already exists.
    # ------------------------------------------------------------------
    def load(self):
        with open(self.filepath, "r") as f:
            data = json.load(f)
        self.chain = [Block.from_dict(b) for b in data]


    # ------------------------------------------------------------------
    # expire_blocks
    # Checks all blocks for expired TTLs and wipes their payloads.
    # Call this periodically (e.g. every 30 seconds) from the app.
    # ------------------------------------------------------------------
    def expire_blocks(self):
        changed = False
        for block in self.chain:
            if block.encrypted_data != "[EXPIRED]" and block.is_expired():
                block.wipe_payload()
                changed = True
        if changed:
            self.save()


    # ------------------------------------------------------------------
    # get_messages
    # Returns all non-genesis, non-expired blocks as a list of dicts.
    # The GUI calls this to render the chat window.
    # ------------------------------------------------------------------
    def get_messages(self):
        messages = []
        for block in self.chain[1:]:   # skip genesis block at index 0
            if block.encrypted_data != "[EXPIRED]":
                messages.append(block.to_dict())
        return messages


    # ------------------------------------------------------------------
    # get_all_blocks_for_explorer
    # Returns ALL blocks including genesis and expired ones.
    # Used by the chain explorer screen to show the full picture.
    # ------------------------------------------------------------------
    def get_all_blocks_for_explorer(self):
        valid, bad = self.is_valid()
        result = []
        for block in self.chain:
            d = block.to_dict()
            d["tampered"] = (block.index in bad)
            d["expired"]  = (block.encrypted_data == "[EXPIRED]")
            result.append(d)
        return result


    def __len__(self):
        return len(self.chain)


    def __repr__(self):
        return f"Blockchain(chat_id={self.chat_id}, blocks={len(self.chain)})"
