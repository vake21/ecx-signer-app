# ECX Signer — app

ECX Signer is an air-gapped signing device for **eCash (ECX)**, the Bitcoin hard fork with
BIP 300/301 drivechains. This repository is its app: the Python code that runs on the device
and handles the menus, loading seeds, reviewing transactions and signing them. It is frozen into
the ESP32 firmware by [vake21/ecx-signer-builder](https://github.com/vake21/ecx-signer-builder),
which is where to start if you want to build or flash a device.

> **Test software only.** ECX Signer is early and experimental. Use a throwaway seed and small
> amounts until it has been tested much further.

## How it differs from SeedSigner

This is a fork of [SeedSigner](https://github.com/SeedSigner/seedsigner), by way of Keith Mukai's
ESP32 integration branch ([kdmukAI-bot/seedsigner](https://github.com/kdmukAI-bot/seedsigner),
`integration/lvgl-mpy`). ECX keeps Bitcoin's key, address and transaction formats, so most of
SeedSigner applies unchanged. What ECX Signer changes:

- **ECX only.** Networks are named ECX Mainnet / ECX Testnet / ECX Regtest, and amounts read
  "ecx" / "sats". It is not meant for signing Bitcoin transactions.
- **Drivechain deposits.** A deposit into a BIP 300 sidechain (e.g. Thunder or zSide) is shown as
  "Deposit to *sidechain*" with the amount and the sidechain address, instead of failing. See
  `src/seedsigner/models/drivechains.py`.
- **PSBT v2 round trip.** The signed PSBT keeps the version it arrived in, so the ECX node's
  `combinepsbt` accepts it (the node creates PSBT v2 by default).
- **Branding.** ECX Signer naming; SeedSigner's sponsor logos are turned off; the Donate screen
  is now an About screen crediting SeedSigner.

Signing has been tested end to end against the ECX node: on regtest, and on mainnet with a
small amount (the node created a PSBT, this app signed it, and the node accepted and mined the
transaction).

## Running the tests

The app's logic runs on an ordinary computer (Python 3.10+):

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ../embit            # or: pip install embit==0.8.0
pip install -r requirements.txt -r tests/requirements.txt
pip install -e .
pytest
```

On macOS, install `zbar` (`brew install zbar`) and run with
`DYLD_LIBRARY_PATH=/opt/homebrew/lib pytest`.

## Credits and licence

ECX Signer's app is built on [SeedSigner](https://seedsigner.com), © 2021 SeedSigner, released
under the MIT License: see [LICENSE.md](LICENSE.md), which applies to this repository, including
ECX Signer's changes. Thanks to the SeedSigner contributors and to Keith Mukai for the ESP32 and
LVGL work this fork builds on. SeedSigner's original README, about the Raspberry Pi device, is
kept at [docs/SEEDSIGNER-README.md](docs/SEEDSIGNER-README.md).

ECX Signer is independent and **not affiliated with or endorsed by** SeedSigner, Keith Mukai, or
eCash.com. To support the original project, see [seedsigner.com](https://seedsigner.com).
