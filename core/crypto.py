# core/crypto.py
# Handles ALL cryptographic operations in ChainCrypt.
#
# Two layers of encryption are used:
#
#   Layer 1 — RSA (asymmetric):
#     - Each user has a public/private key pair
#     - Public key  = shared freely, used to ENCRYPT for that person
#     - Private key = secret, used to DECRYPT messages and SIGN outgoing ones
#
#   Layer 2 — AES-256 (symmetric):
#     - A random 32-byte key is generated per message
#     - The actual message text is encrypted with AES (fast, efficient)
#     - The AES key is then RSA-encrypted for each recipient
#     - This hybrid approach is what Signal, PGP, and HTTPS all use

import os
import base64
import json

from cryptography.hazmat.primitives                        import hashes, serialization
from cryptography.hazmat.primitives.asymmetric             import rsa, padding
from cryptography.hazmat.primitives.ciphers                import Cipher, algorithms, modes
from cryptography.hazmat.primitives.kdf.pbkdf2             import PBKDF2HMAC
from cryptography.hazmat.backends                          import default_backend


# ======================================================================
# KEY GENERATION
# ======================================================================

def generate_key_pair():
    """
    Generates a 2048-bit RSA private/public key pair.
    Returns (private_key_object, public_key_object).
    These are in-memory objects — use save_private_key / save_public_key
    to write them to PEM files.
    """
    private_key = rsa.generate_private_key(
        public_exponent = 65537,    # Standard value — always use this
        key_size        = 2048,     # 2048 bits = secure for our purposes
        backend         = default_backend()
    )
    public_key = private_key.public_key()
    return private_key, public_key


def save_private_key(private_key, filepath, passphrase: str):
    """
    Saves the private key to a PEM file, encrypted with the user's passphrase.
    Without the passphrase, the file is unreadable — even if someone steals it.

    passphrase must be a string — we encode it to bytes internally.
    """
    pem = private_key.private_bytes(
        encoding         = serialization.Encoding.PEM,
        format           = serialization.PrivateFormat.PKCS8,
        encryption_algorithm = serialization.BestAvailableEncryption(
            passphrase.encode()
        )
    )
    with open(filepath, "wb") as f:
        f.write(pem)


def save_public_key(public_key, filepath):
    """
    Saves the public key to a PEM file — no encryption needed,
    this file is meant to be shared with contacts.
    """
    pem = public_key.public_bytes(
        encoding = serialization.Encoding.PEM,
        format   = serialization.PublicFormat.SubjectPublicKeyInfo
    )
    with open(filepath, "wb") as f:
        f.write(pem)


def load_private_key(filepath, passphrase: str):
    """
    Loads a private key from a PEM file using the passphrase to decrypt it.
    Raises ValueError if the passphrase is wrong.
    """
    with open(filepath, "rb") as f:
        pem_data = f.read()
    return serialization.load_pem_private_key(
        pem_data,
        password = passphrase.encode(),
        backend  = default_backend()
    )


def load_public_key(filepath):
    """
    Loads a public key from a PEM file. No passphrase needed.
    """
    with open(filepath, "rb") as f:
        pem_data = f.read()
    return serialization.load_pem_public_key(pem_data, backend=default_backend())


def public_key_to_string(public_key):
    """Converts a public key object to a base64 string for storage in JSON."""
    pem = public_key.public_bytes(
        encoding = serialization.Encoding.PEM,
        format   = serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return base64.b64encode(pem).decode()


def string_to_public_key(key_string):
    """Converts a base64 string back to a public key object."""
    pem = base64.b64decode(key_string.encode())
    return serialization.load_pem_public_key(pem, backend=default_backend())


def get_key_fingerprint(public_key):
    """
    Returns a short human-readable fingerprint of a public key.
    Used in the key verification / QR code screen.
    Format: "a3f9 b2c1 d4e5 f6a7 b8c9 d0e1 f2a3 b4c5"
    """
    import hashlib
    pem = public_key.public_bytes(
        encoding = serialization.Encoding.PEM,
        format   = serialization.PublicFormat.SubjectPublicKeyInfo
    )
    digest = hashlib.sha256(pem).hexdigest()
    # Group into blocks of 4 for readability
    return " ".join(digest[i:i+4] for i in range(0, 32, 4))


# ======================================================================
# AES ENCRYPTION / DECRYPTION
# ======================================================================

def aes_encrypt(plaintext: str, aes_key: bytes) -> str:
    """
    Encrypts a plaintext string with AES-256-CBC.

    AES needs:
      - A 32-byte key (256 bits)
      - A random 16-byte IV (initialisation vector) — like a salt for AES.
        A new IV is generated for every encryption so the same message
        encrypts differently each time.

    Returns a base64-encoded string: IV + ciphertext
    (both parts are needed to decrypt, so we bundle them together)
    """
    iv         = os.urandom(16)       # fresh random IV every time
    padded     = _pad(plaintext.encode())
    cipher     = Cipher(algorithms.AES(aes_key), modes.CBC(iv), backend=default_backend())
    encryptor  = cipher.encryptor()
    ciphertext = encryptor.update(padded) + encryptor.finalize()

    # Bundle IV + ciphertext and encode as base64 for safe JSON storage
    return base64.b64encode(iv + ciphertext).decode()


def aes_decrypt(ciphertext_b64: str, aes_key: bytes) -> str:
    """
    Decrypts an AES-256-CBC ciphertext produced by aes_encrypt.
    Splits the base64 blob back into IV and ciphertext, then decrypts.
    """
    raw        = base64.b64decode(ciphertext_b64.encode())
    iv         = raw[:16]             # first 16 bytes = IV
    ciphertext = raw[16:]             # rest = actual ciphertext
    cipher     = Cipher(algorithms.AES(aes_key), modes.CBC(iv), backend=default_backend())
    decryptor  = cipher.decryptor()
    padded     = decryptor.update(ciphertext) + decryptor.finalize()
    return _unpad(padded).decode()


def _pad(data: bytes) -> bytes:
    """PKCS7 padding — AES requires input to be a multiple of 16 bytes."""
    pad_len = 16 - (len(data) % 16)
    return data + bytes([pad_len] * pad_len)


def _unpad(data: bytes) -> bytes:
    """Removes PKCS7 padding after decryption."""
    pad_len = data[-1]
    return data[:-pad_len]


# ======================================================================
# RSA ENCRYPTION / DECRYPTION  (for the AES key)
# ======================================================================

def rsa_encrypt(data: bytes, public_key) -> str:
    """
    Encrypts raw bytes (typically the 32-byte AES key) using an RSA public key.
    Uses OAEP padding — the modern, secure padding scheme.
    Returns base64-encoded ciphertext string.
    """
    ciphertext = public_key.encrypt(
        data,
        padding.OAEP(
            mgf       = padding.MGF1(algorithm=hashes.SHA256()),
            algorithm = hashes.SHA256(),
            label     = None
        )
    )
    return base64.b64encode(ciphertext).decode()


def rsa_decrypt(ciphertext_b64: str, private_key) -> bytes:
    """
    Decrypts an RSA-OAEP ciphertext using the recipient's private key.
    Returns the original raw bytes (the AES key).
    """
    ciphertext = base64.b64decode(ciphertext_b64.encode())
    return private_key.decrypt(
        ciphertext,
        padding.OAEP(
            mgf       = padding.MGF1(algorithm=hashes.SHA256()),
            algorithm = hashes.SHA256(),
            label     = None
        )
    )


# ======================================================================
# DIGITAL SIGNATURES
# ======================================================================

def sign_data(data: str, private_key) -> str:
    """
    Signs a string with the sender's private key using RSA-PSS.

    PSS (Probabilistic Signature Scheme) is the modern, secure RSA
    signature standard. The signature proves:
      1. This exact data was signed (not a different version)
      2. Only the holder of this private key signed it

    Returns a base64-encoded signature string.
    """
    signature = private_key.sign(
        data.encode(),
        padding.PSS(
            mgf        = padding.MGF1(hashes.SHA256()),
            salt_length= padding.PSS.MAX_LENGTH
        ),
        hashes.SHA256()
    )
    return base64.b64encode(signature).decode()


def verify_signature(data: str, signature_b64: str, public_key) -> bool:
    """
    Verifies a signature using the sender's public key.
    Returns True if the signature is valid, False if not.
    A False result means the data was tampered with OR the wrong key was used.
    """
    try:
        signature = base64.b64decode(signature_b64.encode())
        public_key.verify(
            signature,
            data.encode(),
            padding.PSS(
                mgf        = padding.MGF1(hashes.SHA256()),
                salt_length= padding.PSS.MAX_LENGTH
            ),
            hashes.SHA256()
        )
        return True
    except Exception:
        return False


# ======================================================================
# HIGH-LEVEL MESSAGE ENCRYPT / DECRYPT
# These are the functions the rest of the app actually calls.
# They combine AES + RSA into one clean operation.
# ======================================================================

def encrypt_message(plaintext: str, recipient_public_keys: dict) -> tuple:
    """
    Encrypts a message for one or more recipients.

    How it works:
      1. Generate a random 32-byte AES session key
      2. Encrypt the message with AES (fast)
      3. Encrypt the AES key with each recipient's RSA public key
         so only they can unlock it

    recipient_public_keys: {"bob": <public_key_obj>, "carol": <public_key_obj>}

    Returns:
      encrypted_data  : the AES-encrypted message (str)
      encrypted_keys  : {"bob": <rsa_encrypted_aes_key>, ...}
    """
    aes_key       = os.urandom(32)       # 256-bit random key
    encrypted_data = aes_encrypt(plaintext, aes_key)

    encrypted_keys = {}
    for username, pub_key in recipient_public_keys.items():
        encrypted_keys[username] = rsa_encrypt(aes_key, pub_key)

    return encrypted_data, encrypted_keys


def decrypt_message(encrypted_data: str, encrypted_keys: dict,
                    username: str, private_key) -> str:
    """
    Decrypts a message for the current user.

    How it works:
      1. Find this user's entry in encrypted_keys
      2. Decrypt it with their RSA private key to get the AES key
      3. Decrypt the message with the AES key

    Raises KeyError if this user has no entry in encrypted_keys
    (they weren't a recipient — can't read this message).
    """
    if username not in encrypted_keys:
        raise KeyError(f"{username} is not a recipient of this message")

    aes_key = rsa_decrypt(encrypted_keys[username], private_key)
    return aes_decrypt(encrypted_data, aes_key)
