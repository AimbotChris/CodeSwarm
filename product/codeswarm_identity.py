"""Shared local computer display-name validation and reading (no dependencies)."""
from pathlib import Path
import unicodedata

NAME_FILE = Path('/etc/code-swarm/computer-name')


def validate_name(value):
    if not isinstance(value, str):
        raise ValueError('Enter a computer name.')
    value = unicodedata.normalize('NFC', value.strip())
    if (not 1 <= len(value) <= 48
            or not all(c.isalnum() or c in " ._()-'" for c in value)
            or not any(c.isalnum() for c in value)):
        raise ValueError('Use 1–48 letters, numbers, spaces, or . _ ( ) - and apostrophes.')
    return value


def read_name(path=None):
    try:
        return validate_name((path or NAME_FILE).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return ''
