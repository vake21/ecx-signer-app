"""Unsigned transactions (PSBTs) read from, and signed ones written to, the microSD.

For boards without a camera: a wallet saves a ``.psbt`` file to the card, the device
signs it, and writes ``<name>-signed.psbt`` beside it for the wallet to load. Files
live in the card's top folder. Both binary PSBTs (what wallets such as Sparrow save)
and base64 or hex text are accepted.
"""
import os

from seedsigner.compat import IS_MICROPYTHON

PSBT_SUFFIX = ".psbt"
SIGNED_SUFFIX = "-signed.psbt"
# Far above any real transaction; stops a stray large file from exhausting memory.
MAX_PSBT_BYTES = 1024 * 1024
_MAGIC = b"psbt\xff"


class PSBTFileError(Exception):
    """A file that can't be used, with a message fit to show on screen."""


def microsd_root() -> str:
    """The card's top folder on this platform."""
    if IS_MICROPYTHON:
        from seedsigner.models.settings_definition import SettingsConstants
        return SettingsConstants.MICROSD_MOUNT
    from seedsigner.hardware.microsd import MicroSD
    return os.environ.get("SEEDSIGNER_MICROSD_DIR", MicroSD.MOUNT_POINT)


def list_psbt_files(root: str) -> list:
    """Unsigned ``.psbt`` files in ``root``, sorted by name. Leaves out our own
    ``-signed`` output and the ``._`` copies macOS writes onto FAT cards."""
    try:
        names = os.listdir(root)
    except OSError:
        return []
    found = []
    for name in names:
        lower = name.lower()
        if not lower.endswith(PSBT_SUFFIX) or lower.endswith(SIGNED_SUFFIX):
            continue
        if name.startswith("."):
            continue
        found.append(name)
    found.sort()
    return found


def parse_psbt_bytes(data: bytes):
    """A PSBT from a file's contents: binary, or base64/hex text."""
    from embit.psbt import PSBT

    try:
        if data.startswith(_MAGIC):
            return PSBT.parse(data)
        text = data.decode().strip()
        if not text:
            raise ValueError("empty")
        return PSBT.from_string(text)
    except Exception:
        raise PSBTFileError("This file isn't a valid PSBT.")


def read_psbt_file(root: str, name: str):
    path = root + "/" + name
    try:
        size = os.stat(path)[6]
    except OSError:
        raise PSBTFileError("The file could not be found. Was the card removed?")
    if size > MAX_PSBT_BYTES:
        raise PSBTFileError("This file is too large to be a transaction.")
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        raise PSBTFileError("The file could not be read.")
    return parse_psbt_bytes(data)


def signed_name(name: str) -> str:
    """``spend.psbt`` -> ``spend-signed.psbt``."""
    return name[: -len(PSBT_SUFFIX)] + SIGNED_SUFFIX


def write_signed_psbt(root: str, name: str, psbt) -> str:
    """Save the signed PSBT (binary) next to the original; returns the new file's
    name. Replaces an earlier signed copy of the same file."""
    out = signed_name(name)
    path = root + "/" + out
    try:
        with open(path, "wb") as f:
            f.write(psbt.serialize())
            f.flush()
            fsync = getattr(os, "fsync", None)
            if fsync is not None:
                fsync(f.fileno())
    except OSError:
        raise PSBTFileError("The signed file could not be saved. Is the card still in?")
    return out
