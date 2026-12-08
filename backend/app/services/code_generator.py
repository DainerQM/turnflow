"""Códigos cortos de local y slugs. Python puro."""

import re
import secrets
import unicodedata

# Sin 0/O, 1/I/L: el código se dicta o se escribe a mano desde un cartel.
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 6
MAX_SLUG_BASE = 100


def generate_business_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def slugify(text: str) -> str:
    """'Barbería Ñandú #1' -> 'barberia-nandu-1'."""
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")
    return slug[:MAX_SLUG_BASE].strip("-") or "local"