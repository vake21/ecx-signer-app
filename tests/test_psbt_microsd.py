"""Signing a PSBT file from the microSD (boards without a camera): the file helpers,
and the full flow from Tools to the saved <name>-signed.psbt."""
import os
import tempfile
from binascii import a2b_base64

import pytest
from base import FlowTest, FlowStep
from ur_native import requires_native_ur
from embit.psbt import PSBT

from seedsigner.models import psbt_file
from seedsigner.models.psbt_parser import PSBTParser
from seedsigner.views.view import MainMenuView
from seedsigner.views import psbt_views, scan_views, seed_views, tools_views

# The regtest PSBT and SeedQR from test_flows_psbt (single-sig P2WPKH, 2 inputs).
PSBT_B64 = "cHNidP8BANgCAAAAAsTXZs3fz/dmGb6M80+jjvJZdYya+cw5bT/dGuhZFdSlAAAAAAD9////qo6xg/UZAvUkcbse1F+C9zbP/FeZNjThx7SCIn6eMCgBAAAAAP3///8EQOIBAAAAAAAWABSkZPM7kLcTRE2En1t33/0RCHgMjQXYnnYAAAAAFgAUKMaPRKXdY4m8iKrE9j+rycskJU1A4gEAAAAAABYAFPYc9wiHRrYKAZYLLztREAwpPBIwipVcAwAAAAAWABSiFuiJIa4NrxLUBVQNS0NIun6DDtoRAABPAQQ1h88DBcQGZIAAAAA+0J+jlNL3dpWwlnBi8Dx+Ipg4e6uvB3HdjzFPX7r9CAOOlAIxgII+/xCcj+XoEenKH7wj5s5wlu7Q7CCZWFLGLhA5Su0UVAAAgAEAAIAAAACAAAEA7QIAAAAEE6njX/fnvn7hbkKIRcxzNYFOSfbCdNeWnd7Fe/1UcQ0BAAAAAP3///8TqeNf9+e+fuFuQohFzHM1gU5J9sJ015ad3sV7/VRxDQMAAAAA/f///xOp41/3575+4W5CiEXMczWBTkn2wnTXlp3exXv9VHENBAAAAAD9////E6njX/fnvn7hbkKIRcxzNYFOSfbCdNeWnd7Fe/1UcQ0GAAAAAP3///8CUnheAwAAAAAWABRCfygPJ+Fjsx4BknYvvm3A3qKn2xJ/XQcAAAAAF6kU1I4TAst5nAj15ey7vwe5cM3OFq+HlhEAAAEBH1J4XgMAAAAAFgAUQn8oDyfhY7MeAZJ2L75twN6ip9sBAwQBAAAAIgYCo7sfm78RQY3B5n0ac/QF8VtMAzFnci+h5D1MtpgRY7oYOUrtFFQAAIABAACAAAAAgAEAAAAGAAAAAAEAcQIAAAABxY7wh0nsfJQfzWrD/9rN9BYsM+iOmPaO6I0ANFgO/PcAAAAAAP3///8CptiUAAAAAAAWABRIm4HhQY/TzOjeWSPRrbuJo9MlW826oHYAAAAAFgAU0z+0L2QSLGtyQTn8FhbCpcI7jbliAQAAAQEfzbqgdgAAAAAWABTTP7QvZBIsa3JBOfwWFsKlwjuNuQEDBAEAAAAiBgITHmebEANk81CraV4xZIpqkNjjw0tIvezl1Ism1NRH3Rg5Su0UVAAAgAEAAIAAAACAAQAAAAAAAAAAIgICuTT7WnuiUTpObjWnZFHzIeEvW9PTB+1LLVFNQJVFeIIYOUrtFFQAAIABAACAAAAAgAEAAAAHAAAAACICAk8f3hpc5C35chgSg+Pe2zZ9IhHREd4aKW2+yAMRIFeqGDlK7RRUAACAAQAAgAAAAIABAAAACQAAAAAAIgIDjt1CjvrnMMnjbmTNKUAYoKEDRbmKjNjbq+6Ppqj3bqQYOUrtFFQAAIABAACAAAAAgAEAAAAIAAAAAA=="
SEEDQR = "080115060387063104071857067618681125136207731354"


def test_lists_only_unsigned_psbt_files(tmp_path):
    for name in ["b.psbt", "A.PSBT", "a-signed.psbt", "._b.psbt", "notes.txt", "c.psbt.bak"]:
        (tmp_path / name).write_bytes(b"x")
    assert psbt_file.list_psbt_files(str(tmp_path)) == ["A.PSBT", "b.psbt"]
    assert psbt_file.list_psbt_files(str(tmp_path / "missing")) == []


def test_reads_binary_base64_and_hex(tmp_path):
    raw = a2b_base64(PSBT_B64)
    expected = PSBT.parse(raw).serialize()
    for name, data in [
        ("bin.psbt", raw),
        ("b64.psbt", (PSBT_B64 + "\n").encode()),
        ("hex.psbt", raw.hex().encode()),
    ]:
        (tmp_path / name).write_bytes(data)
        assert psbt_file.read_psbt_file(str(tmp_path), name).serialize() == expected


def test_rejects_bad_files(tmp_path):
    (tmp_path / "junk.psbt").write_bytes(b"hello")
    (tmp_path / "empty.psbt").write_bytes(b"")
    for name in ["junk.psbt", "empty.psbt", "gone.psbt"]:
        with pytest.raises(psbt_file.PSBTFileError):
            psbt_file.read_psbt_file(str(tmp_path), name)
    (tmp_path / "big.psbt").write_bytes(b"0" * (psbt_file.MAX_PSBT_BYTES + 1))
    with pytest.raises(psbt_file.PSBTFileError, match="too large"):
        psbt_file.read_psbt_file(str(tmp_path), "big.psbt")


def test_signed_name_and_write(tmp_path):
    assert psbt_file.signed_name("spend.psbt") == "spend-signed.psbt"
    assert psbt_file.signed_name("Spend.PSBT") == "Spend-signed.psbt"
    psbt = PSBT.parse(a2b_base64(PSBT_B64))
    assert psbt_file.write_signed_psbt(str(tmp_path), "spend.psbt", psbt) == "spend-signed.psbt"
    assert (tmp_path / "spend-signed.psbt").read_bytes() == psbt.serialize()
    with pytest.raises(psbt_file.PSBTFileError):
        psbt_file.write_signed_psbt(str(tmp_path / "missing"), "spend.psbt", psbt)



class TestPSBTMicroSDFlows(FlowTest):

    def setup_method(self):
        super().setup_method()
        self.card = tempfile.mkdtemp()
        os.environ["SEEDSIGNER_MICROSD_DIR"] = self.card

    def teardown_method(self):
        os.environ.pop("SEEDSIGNER_MICROSD_DIR", None)
        super().teardown_method()


    def test_sign_from_microsd_saves_signed_file(self):
        with open(os.path.join(self.card, "spend.psbt"), "wb") as f:
            f.write(a2b_base64(PSBT_B64))

        def load_seed_into_decoder(view: scan_views.ScanView):
            view.decoder.add_data(SEEDQR)

        self.run_sequence([
            FlowStep(MainMenuView, button_data_selection=MainMenuView.TOOLS),
            FlowStep(tools_views.ToolsMenuView, button_data_selection=tools_views.ToolsMenuView.SIGN_FROM_MICROSD),
            FlowStep(psbt_views.PSBTMicroSDSelectFileView, screen_return_value=0),
            FlowStep(psbt_views.PSBTSelectSeedView, button_data_selection=psbt_views.PSBTSelectSeedView.SCAN_SEED),
            FlowStep(scan_views.ScanSeedQRView, before_run=load_seed_into_decoder),
            FlowStep(seed_views.SeedFinalizeView, button_data_selection=seed_views.SeedFinalizeView.FINALIZE),
            FlowStep(seed_views.SeedOptionsView, is_redirect=True),
            FlowStep(psbt_views.PSBTOverviewView),
            FlowStep(psbt_views.PSBTMathView),
            FlowStep(psbt_views.PSBTAddressDetailsView, button_data_selection=0),
            FlowStep(psbt_views.PSBTChangeDetailsView, button_data_selection=psbt_views.PSBTChangeDetailsView.NEXT),
            FlowStep(psbt_views.PSBTChangeDetailsView, button_data_selection=psbt_views.PSBTChangeDetailsView.NEXT),
            FlowStep(psbt_views.PSBTChangeDetailsView, button_data_selection=psbt_views.PSBTChangeDetailsView.NEXT),
            FlowStep(psbt_views.PSBTFinalizeView, button_data_selection=psbt_views.PSBTFinalizeView.APPROVE_PSBT),
            FlowStep(psbt_views.PSBTSignedMicroSDSaveView, button_data_selection=psbt_views.PSBTSignedMicroSDSaveView.DONE),
            FlowStep(MainMenuView),
        ])

        signed = PSBT.parse(open(os.path.join(self.card, "spend-signed.psbt"), "rb").read())
        unsigned = PSBT.parse(a2b_base64(PSBT_B64))
        assert PSBTParser.sig_count(signed) > PSBTParser.sig_count(unsigned)
        assert self.controller.psbt_source_file is None


    def test_no_card_shows_a_warning(self):
        self.mock_microsd.is_inserted = False
        self.run_sequence([
            FlowStep(MainMenuView, button_data_selection=MainMenuView.TOOLS),
            FlowStep(tools_views.ToolsMenuView, button_data_selection=tools_views.ToolsMenuView.SIGN_FROM_MICROSD),
            FlowStep(psbt_views.PSBTMicroSDSelectFileView, is_redirect=True),
            FlowStep(psbt_views.PSBTFileErrorView),
        ])


    def test_no_files_shows_a_warning(self):
        self.run_sequence([
            FlowStep(MainMenuView, button_data_selection=MainMenuView.TOOLS),
            FlowStep(tools_views.ToolsMenuView, button_data_selection=tools_views.ToolsMenuView.SIGN_FROM_MICROSD),
            FlowStep(psbt_views.PSBTMicroSDSelectFileView, is_redirect=True),
            FlowStep(psbt_views.PSBTFileErrorView),
        ])


    def test_bad_file_shows_a_warning(self):
        with open(os.path.join(self.card, "junk.psbt"), "wb") as f:
            f.write(b"not a psbt")
        self.run_sequence([
            FlowStep(psbt_views.PSBTMicroSDSelectFileView, screen_return_value=0),
            FlowStep(psbt_views.PSBTFileErrorView),
        ])
