"""Generate a VAPID P-256 keypair for Web Push notifications.

Run manually and paste the printed lines into backend/.env:
    /Users/sathivik/myenv/bin/python backend/scripts/generate_vapid_keys.py
"""

import base64
from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid


def generate_vapid_env_lines() -> tuple[str, str]:
    """Return (public_key_b64, private_key_b64) in URL-safe base64 without padding."""
    vapid = Vapid()
    vapid.generate_keys()

    pub_bytes = vapid.public_key.public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )
    priv_num = vapid.private_key.private_numbers().private_value
    priv_bytes = priv_num.to_bytes(32, byteorder="big")

    pub_b64 = base64.urlsafe_b64encode(pub_bytes).rstrip(b"=").decode("ascii")
    priv_b64 = base64.urlsafe_b64encode(priv_bytes).rstrip(b"=").decode("ascii")
    return pub_b64, priv_b64


if __name__ == "__main__":
    pub, priv = generate_vapid_env_lines()
    print(f"VAPID_PUBLIC_KEY={pub}")
    print(f"VAPID_PRIVATE_KEY={priv}")
    print("# Also add:")
    print("# VAPID_SUBJECT=mailto:you@example.com")
