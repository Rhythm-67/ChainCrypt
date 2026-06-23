# ChainCrypt 🔗

> Blockchain-secured peer-to-peer messaging. No servers. No middlemen. Every message is a block.

---

## Features

- **End-to-end encryption** — AES-256 + RSA hybrid encryption
- **Digital signatures** — every message is signed with the sender's private key
- **Immutable blockchain** — messages stored as tamper-evident blocks in JSON files
- **Tamper detection** — chain explorer shows invalid blocks in real time
- **Self-destructing messages** — set a timer; payload wiped after expiry
- **Group chats** — multi-recipient encryption, one block per message
- **QR key verification** — verify contacts' identities in person
- **Offline message queue** — pending.json delivers messages when peers reconnect
- **P2P networking** — no central server; users connect directly
- **Dark / light theme**

---

## Project Structure

```
chaincrypt/
├── main.py                     ← Run this to start
├── requirements.txt
├── core/
│   ├── block.py                ← Block data structure
│   ├── blockchain.py           ← Chain management + JSON I/O
│   ├── crypto.py               ← RSA, AES, signatures
│   ├── user.py                 ← User identity, keys, conversations
│   └── network.py              ← P2P TCP networking
├── gui/
│   ├── styles.py               ← Colours, fonts, theme
│   ├── login_window.py         ← Login / key generation screen
│   ├── chat_window.py          ← Main chat interface
│   ├── chain_explorer.py       ← Block visualiser + tamper demo
│   └── key_verify.py           ← QR fingerprint verification
└── data/
    └── <username>/             ← Auto-created per user
        ├── <username>_private.pem
        ├── <username>_public.pem
        ├── contacts.json
        ├── groups.json
        ├── pending.json
        ├── settings.json
        └── chain_<chat_id>.json
```

---

## Setup

```bash
# 1. Clone / download the project
# 2. Install dependencies
pip install -r requirements.txt

# 3. Run
python main.py
```

---

## Testing locally (two users on one machine)

Open **two terminals** and run the app twice:

**Terminal 1 — Alice**
```bash
python main.py
# Username: alice  |  Port: 5000
```

**Terminal 2 — Bob**
```bash
python main.py
# Username: bob  |  Port: 5001
```

In Alice's app, use the right panel to connect to `127.0.0.1:5001`.
In Bob's app, connect to `127.0.0.1:5000`.

They will exchange public keys via the handshake automatically.

---

## How it works

1. Alice types a message → encrypted with AES-256 using a random session key
2. The session key is RSA-encrypted with Bob's public key
3. Alice signs the encrypted data with her private key
4. A new Block is created: `{encrypted_data, encrypted_keys, signature, prev_hash}`
5. The block is hashed (SHA-256) and appended to `chain_dm_alice_bob.json`
6. The block is broadcast to Bob over TCP
7. Bob's app validates the hash chain, decrypts with his private key, verifies signature
8. The message appears in Bob's chat window

---

## Built with

- **Python 3.10+**
- `customtkinter` — GUI
- `cryptography` — RSA + AES
- `qrcode` — key fingerprint QR codes
- `hashlib` (built-in) — SHA-256
- `socket` + `threading` (built-in) — P2P networking
