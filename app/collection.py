"""Collection names chosen by callers to label groups of sources."""

from __future__ import annotations

MAX_COLLECTION_NAME_LENGTH = 255


def validate_collection_name(name: str) -> str:
    """Check that a collection name is a usable, unambiguous label.

    Names are case-sensitive and never normalized, so surrounding whitespace and
    control characters are rejected instead of silently altered.

    Args:
        name: Caller-supplied collection name.

    Returns:
        The unchanged name.

    Raises:
        ValueError: The name is empty, too long, or contains unsupported characters.
    """

    if not isinstance(name, str) or not name.strip():
        raise ValueError("A nonempty collection name is required")

    if len(name) > MAX_COLLECTION_NAME_LENGTH:
        raise ValueError(
            f"Collection names must be at most {MAX_COLLECTION_NAME_LENGTH} characters"
        )

    if name != name.strip() or not name.isprintable():
        raise ValueError(
            "Collection names must not contain control characters "
            "or leading/trailing whitespace"
        )

    return name
