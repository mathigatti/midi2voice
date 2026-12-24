"""Find the CHiAKi voicebank, downloading the official release the first time."""
import hashlib
import os
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

VERSION = "1.8.3"
URL = f"https://huggingface.co/chiakic/chiaki-diffsinger/resolve/v{VERSION}/Chiaki.zip"
SHA256 = "2fe632a2b28c7151422da4b1c9d706477717b1d86bbd69615d5c3c33ad6540b3"
TERMS = "https://chiaki.ch/en/character/chiaki#chiaki-terms"


def cache_folder():
    return Path(os.environ.get("MIDI2VOICE_HOME") or Path.home()/".cache"/"midi2voice")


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
        digest = hashlib.sha256()
        with urllib.request.urlopen(URL, timeout=60) as response, open(archive, "wb") as f:
            total = int(response.headers.get("Content-Length") or 0)
            done = shown = 0
            while chunk := response.read(1 << 20):
                f.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                if total and done*20//total > shown:
                    shown = done*20//total
                    print(f"  {shown*5}%", file=sys.stderr, flush=True)
        if digest.hexdigest() != SHA256:
            raise RuntimeError("The voice download is corrupt or incomplete. Try again.")
        with zipfile.ZipFile(archive) as z:
            z.extractall(Path(temp)/"voice")
        model = next((Path(temp)/"voice").glob("*/files/acoustic.onnx"), None)
        if model is None:
            raise RuntimeError("The voice download has an unexpected layout")
        if target.exists():
            shutil.rmtree(target)
        os.replace(model.parent.parent, target)
