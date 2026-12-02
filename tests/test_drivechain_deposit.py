"""
ECX Signer: drivechain (BIP 300) deposits in PSBTs.

A deposit spends the sidechain's current treasury output (the "CTIP") plus the
user's coins, and creates a new, larger treasury output followed by an OP_RETURN
carrying the depositor's sidechain address. The treasury script on ECX is
OP_DRIVECHAIN(0xb7) OP_PUSHBYTES_1 <slot> OP_TRUE.
"""
import pytest
from binascii import a2b_base64

from embit.psbt import PSBT, InputScope, OutputScope
from embit.script import Script
from embit.transaction import TransactionInput, TransactionOutput

from seedsigner.models.drivechains import drivechain_name, drivechain_slot, op_return_payload
from seedsigner.models.psbt_parser import PSBTParser
from seedsigner.models.settings_definition import SettingsConstants
from psbt_testing_util import PSBTTestData, create_output


THUNDER = 9
SIDECHAIN_ADDRESS = "s9_2xG7mXhVJpF1kq8vQzWcRtUe3sN4bLy6_5e2f0a"


def treasury_script(slot: int) -> Script:
    return Script(bytes([0xb7, 0x01, slot, 0x51]))


def op_return(payload: bytes) -> Script:
    assert len(payload) <= 75
    return Script(bytes([0x6a, len(payload)]) + payload)


def deposit_psbt(treasury_in: int | None, deposit: int, fee: int, slot: int = THUNDER):
    """
    The single-sig native segwit fixture input, plus (unless treasury_in is None,
    i.e. the sidechain's first deposit) the old treasury as a second input; then
    the new treasury, the sidechain-address OP_RETURN, and change.
    """
    psbt = PSBT.parse(a2b_base64(PSBTTestData.SINGLE_SIG_NATIVE_SEGWIT_1_INPUT))
    user_in = sum(inp.utxo.value for inp in psbt.inputs)

    if treasury_in is not None:
        ctip = InputScope(vin=TransactionInput(b"\x11" * 32, 0, sequence=0xFFFFFFFD))
        ctip.witness_utxo = TransactionOutput(treasury_in, treasury_script(slot))
        psbt.inputs.append(ctip)

    psbt.outputs.clear()
    psbt.outputs.append(OutputScope(vout=TransactionOutput((treasury_in or 0) + deposit, treasury_script(slot))))
    psbt.outputs.append(OutputScope(vout=TransactionOutput(0, op_return(SIDECHAIN_ADDRESS.encode()))))
    psbt.outputs.append(create_output(PSBTTestData.SINGLE_SIG_NATIVE_SEGWIT_CHANGE, user_in - deposit - fee))
    return psbt, user_in


def parse(psbt):
    return PSBTParser(p=psbt, seed=PSBTTestData.seed, network=SettingsConstants.REGTEST)


def test_drivechain_slot_matches_only_the_treasury_script():
    assert drivechain_slot(treasury_script(9)) == 9
    assert drivechain_slot(treasury_script(130)) == 130
    assert drivechain_slot(Script(bytes([0xb4, 0x01, 9, 0x51]))) is None   # BIP 300's OP_NOP5, not ECX's
    assert drivechain_slot(Script(bytes([0xb7, 0x01, 9]))) is None
    assert drivechain_slot(op_return(b"hi")) is None


def test_drivechain_names():
    assert drivechain_name(9) == "Thunder"
    assert drivechain_name(98) == "zSide"
    assert drivechain_name(200) == "Slot 200"


def test_op_return_payload_handles_each_push_form():
    assert op_return_payload(op_return(b"abc").data) == b"abc"
    assert op_return_payload(bytes([0x6a, 0x4c, 3]) + b"xyz") == b"xyz"           # OP_PUSHDATA1
    assert op_return_payload(bytes([0x6a, 0x4d, 3, 0]) + b"xyz") == b"xyz"         # OP_PUSHDATA2
    assert op_return_payload(bytes([0x6a])) == b""


def test_deposit_into_an_existing_treasury():
    treasury_in, deposit, fee = 250_000_000, 30_000_000, 2_000
    psbt, user_in = deposit_psbt(treasury_in, deposit, fee)
    p = parse(psbt)

    # The treasury input is set aside: not counted as the user's, no "mixed inputs" error.
    assert p.num_inputs == 1
    assert p.input_amount == user_in
    assert p.treasury_inputs == {THUNDER: treasury_in}

    # The deposit is the treasury's growth, not the new treasury's whole value.
    assert p.drivechain_deposits == [{
        "slot": THUNDER,
        "amount": deposit,
        "sidechain_address": SIDECHAIN_ADDRESS,
        "output_index": 0,
    }]
    assert p.num_drivechain_deposits == 1
    assert p.spend_amount == deposit
    assert p.num_destinations == 0
    assert p.change_amount == user_in - deposit - fee
    assert p.fee_amount == fee
    assert p.input_amount == p.spend_amount + p.change_amount + p.fee_amount
    # The sidechain-address OP_RETURN is part of the deposit, not a separate OP_RETURN.
    assert p.op_return_data is None


def test_first_deposit_creates_the_treasury():
    deposit, fee = 10_000_000, 1_500
    psbt, user_in = deposit_psbt(None, deposit, fee)
    p = parse(psbt)
    assert p.drivechain_deposits[0]["amount"] == deposit
    assert p.spend_amount == deposit
    assert p.input_amount == p.spend_amount + p.change_amount + p.fee_amount


def test_a_treasury_that_shrinks_is_rejected():
    psbt, _ = deposit_psbt(250_000_000, 30_000_000, 2_000)
    psbt.outputs[0].value = 200_000_000   # less than the treasury being spent
    with pytest.raises(RuntimeError, match="drivechain deposit"):
        parse(psbt)


def test_signing_signs_only_the_users_input():
    psbt, _ = deposit_psbt(250_000_000, 30_000_000, 2_000)
    p = parse(psbt)
    signed = psbt.sign_with(p.root)
    assert signed == 1
    assert len(psbt.inputs[0].partial_sigs) == 1     # the user's input
    assert len(psbt.inputs[1].partial_sigs) == 0     # the treasury needs no signature


# --- Review flow ---------------------------------------------------------------

from base import FlowTest, FlowStep
from seedsigner.views import psbt_views


class TestDrivechainDepositFlow(FlowTest):
    def test_deposit_is_reviewed_between_recipients_and_change(self):
        """
        A deposit PSBT routes Overview -> Math -> the deposit step -> change ->
        Finalize, and the deposit step shows the sidechain, amount and sidechain
        address.
        """
        psbt, _ = deposit_psbt(250_000_000, 30_000_000, 2_000)
        self.settings.set_value(SettingsConstants.SETTING__NETWORK, SettingsConstants.REGTEST)
        self.controller.psbt = psbt
        self.controller.psbt_seed = PSBTTestData.seed
        self.controller.psbt_parser = None

        def check_deposit_screen(view: psbt_views.PSBTDrivechainDepositView):
            dep = view.controller.psbt_parser.drivechain_deposits[view.deposit_num]
            assert dep["slot"] == THUNDER
            assert dep["amount"] == 30_000_000
            assert dep["sidechain_address"] == SIDECHAIN_ADDRESS

        self.run_sequence([
            FlowStep(psbt_views.PSBTOverviewView),
            FlowStep(psbt_views.PSBTMathView),
            FlowStep(psbt_views.PSBTDrivechainDepositView, button_data_selection=0, before_run=check_deposit_screen),
            FlowStep(psbt_views.PSBTChangeDetailsView, button_data_selection=psbt_views.PSBTChangeDetailsView.NEXT),
            # Ends at approval: the signed-QR screen needs the native cUR encoder,
            # which only exists on the device (upstream's own flows skip it off-device).
            FlowStep(psbt_views.PSBTFinalizeView),
        ], initial_destination_view_args={})
