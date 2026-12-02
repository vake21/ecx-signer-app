"""
eCash (ECX) drivechains (BIP 300/301 sidechains), for showing deposits.

A deposit to a drivechain is an ordinary ECX transaction that spends the
sidechain's current treasury output (its "CTIP") along with the user's coins and
creates a new, larger treasury output, followed by an OP_RETURN carrying the
depositor's address on the sidechain. The treasury script is

    OP_DRIVECHAIN OP_PUSHBYTES_1 <slot> OP_TRUE      (b7 01 <slot> 51)

where ECX assigns OP_DRIVECHAIN to OP_NOP8 (0xb7); BIP 300 itself names
OP_NOP5. The treasury input needs no signature, and the deposit amount is the
new treasury value minus the old one.
"""

OP_DRIVECHAIN = 0xb7   # OP_NOP8 on ECX
OP_PUSHBYTES_1 = 0x01
OP_TRUE = 0x51

# Activated ECX drivechains by slot (as of 2026-12-02). A slot not listed here
# still works: it is shown by number.
ECX_DRIVECHAINS = {
    8: "Solana",
    9: "Thunder",
    24: "Elements+",
    46: "Flush",
    47: "Shuttle",
    88: "Sidepot",
    98: "zSide",
    130: "FreeBank",
    131: "Tally",
}


def drivechain_slot(script_pubkey) -> int | None:
    """The sidechain slot if `script_pubkey` is a drivechain treasury output, else None."""
    data = script_pubkey.data
    if (len(data) == 4 and data[0] == OP_DRIVECHAIN
            and data[1] == OP_PUSHBYTES_1 and data[3] == OP_TRUE):
        return data[2]
    return None


def drivechain_name(slot: int) -> str:
    """Human name for a slot, e.g. "Thunder", or "Slot 12" if unknown."""
    return ECX_DRIVECHAINS.get(slot) or "Slot {}".format(slot)


def op_return_payload(data: bytes) -> bytes:
    """
    The data pushed by an OP_RETURN script (OP_RETURN <push>), handling direct
    pushes (1-75 bytes), OP_PUSHDATA1 and OP_PUSHDATA2. Returns b"" if there is
    no push.
    """
    if len(data) < 2:
        return b""
    op = data[1]
    if 1 <= op <= 75:
        return data[2:2 + op]
    if op == 76 and len(data) >= 3:            # OP_PUSHDATA1
        return data[3:3 + data[2]]
    if op == 77 and len(data) >= 4:            # OP_PUSHDATA2
        n = data[2] | (data[3] << 8)
        return data[4:4 + n]
    return data[2:]
