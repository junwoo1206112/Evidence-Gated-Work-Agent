"""Test-only external-key MAC for a retrieval manifest, not workflow authority.

Security depends on key custody outside the data store. A process holding the
key can create valid tags; this does not provide independent attestation.
"""
import hashlib
import hmac
import json


def sign(manifest_id: str, serialized: str, key: bytes) -> str:
    if not manifest_id or not isinstance(key, bytes) or len(key) < 32:
        raise ValueError("manifest ID and at least 32 bytes of external key are required")
    message = json.dumps(["manifest-auth-shadow-v1", manifest_id, serialized], ensure_ascii=False,
                         separators=(",", ":")).encode("utf-8")
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def verify(manifest_id: str, serialized: str, key: bytes, tag: str) -> bool:
    try:
        return isinstance(tag, str) and hmac.compare_digest(sign(manifest_id, serialized, key), tag)
    except (ValueError, TypeError):
        return False
