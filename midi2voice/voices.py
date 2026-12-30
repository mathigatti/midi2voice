"""The voices, and the files they need. These are downloaded the first time."""
import hashlib
import os
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from typing import NamedTuple, Optional

VERSION = "1.8.3"
URL = f"https://huggingface.co/chiakic/chiaki-diffsinger/resolve/v{VERSION}/Chiaki.zip"
SHA256 = "2fe632a2b28c7151422da4b1c9d706477717b1d86bbd69615d5c3c33ad6540b3"
TERMS = "https://chiaki.ch/en/character/chiaki#chiaki-terms"

BANKS = "lite-1"
BANKS_URL = f"https://github.com/mathigatti/midi2voice/releases/download/{BANKS}/"
BANKS_SHA256 = {
    "spanish": "fa4fe1ff8edb054f5740cdae00d94c9b6c1d6ee319e82529b73cfa54c06cb945",
    "english": "f8ca341e2abb755033e9568d2c2569b2847c85b8583834528492abbf2cad47e8",
    "metal": "8e19f376cc0715523c5801bf6364bae5a5117b4ae44f69009af717b46e21a455",
}


class Preset(NamedTuple):
    center: Optional[int] = None  # move the melody by octaves to be near this MIDI key
    formants: float = 1           # size of the voice, below 1 is bigger
    expression: float = 1         # how much the pitch leaves the written notes
    vibrato: float = 1            # lite
    breath: float = 0             # lite, dB of noise
    bright: float = 0             # lite, dB per octave above 1 kHz


VOICES = {
    "female": Preset(),
    "male": Preset(center=55, formants=.78, bright=2.5),
    "idol": Preset(center=70, formants=1.14, expression=.5, vibrato=.6, breath=-2, bright=1.5),
    "metal": Preset(),
}


def cache_folder():
    return Path(os.environ.get("MIDI2VOICE_HOME") or Path.home()/".cache"/"midi2voice")


def fetch(url, sha256, path):
    digest = hashlib.sha256()
    with urllib.request.urlopen(url, timeout=60) as response, open(path, "wb") as f:
        total = int(response.headers.get("Content-Length") or 0)
        done = shown = 0
        while chunk := response.read(1 << 20):
            f.write(chunk)
            digest.update(chunk)
            done += len(chunk)
            if total and done*20//total > shown:
                shown = done*20//total
                print(f"  {shown*5}%", file=sys.stderr, flush=True)
    if digest.hexdigest() != sha256:
        raise RuntimeError("The voice download is corrupt or incomplete. Try again.")


def find_bank(name):
    """Bank of the lite backend: spanish, english or metal."""
    target = cache_folder()/BANKS/f"{name}.npz"
    if not target.is_file():
        print(f"Downloading the {name} lite voice to {target} (only the first time)", file=sys.stderr)
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=target.parent) as temp:
            fetch(f"{BANKS_URL}{name}.npz", BANKS_SHA256.get(name), Path(temp)/"bank")
            os.replace(Path(temp)/"bank", target)
    return target


def is_voicebank(folder):
    return (Path(folder)/"files"/"acoustic.onnx").is_file()


def find_voicebank(folder=None):
    if folder:
        if not is_voicebank(folder):
            raise FileNotFoundError(f"There is no CHiAKi voicebank in {folder}")
        return Path(folder)
    target = cache_folder()/f"chiaki-{VERSION}"
    if not is_voicebank(target):
        download(target)
    return target


def download(target):
    print(f"Downloading the CHiAKi {VERSION} voice to {target} (about 450 MB, only the first time).\n"
          f"By downloading it you agree to its terms: {TERMS}", file=sys.stderr)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        archive = Path(temp)/"voice.zip"
        fetch(URL, SHA256, archive)
        with zipfile.ZipFile(archive) as z:
            z.extractall(Path(temp)/"voice")
        model = next((Path(temp)/"voice").glob("*/files/acoustic.onnx"), None)
        if model is None:
            raise RuntimeError("The voice download has an unexpected layout")
        if target.exists():
            shutil.rmtree(target)
        os.replace(model.parent.parent, target)
