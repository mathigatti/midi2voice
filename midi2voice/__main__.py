import argparse
import sys

from . import BACKENDS, LANGUAGES, renderize_voice


def main():
	ap = argparse.ArgumentParser(prog="midi2voice", description="Singing synthesis from a MIDI file and its lyrics")
	ap.add_argument("-l", "--lyrics", required=True, help="Path to txt file containing the lyrics")
	ap.add_argument("-m", "--midi", required=True, help="Path to midi file")
	ap.add_argument("-lang", "--language", default="english", choices=LANGUAGES, help="Default: english")
	ap.add_argument("-b", "--backend", default="chiaki", choices=list(BACKENDS),
	   help="chiaki is neural and sounds better. lite uses no networks and is much faster and smaller. Default: chiaki")
	ap.add_argument("-v", "--voice", default="female", choices=list(dict.fromkeys(v for b in BACKENDS.values() for v in b)),
	   help="hanami is the most natural, only in English. metal needs -b lite. Default: female")
	ap.add_argument("-t", "--tempo", type=int, help="Song tempo in BPMs. Default: the MIDI tempo")
	ap.add_argument("-p", "--pitch", default=0, type=int, help="Pitch shift, in half tones")
	ap.add_argument("-d", "--destination_folder", default=".", help="Destination folder")
	ap.add_argument("--yeismo", default="sh", choices=["sh", "zh", "y", "jh"], help="Spanish y/ll. sh is rioplatense, y is neutral")

	chiaki = ap.add_argument_group("chiaki options")
	chiaki.add_argument("--voicebank", help="Folder of the CHiAKi or Hanami voicebank. By default it is downloaded once")
	chiaki.add_argument("--steps", type=int, nargs=3, default=(10, 10, 10), metavar=("PITCH", "VARIANCE", "ACOUSTIC"),
	   help="Sampling steps. Fewer is faster. Default: 10 10 10")
	chiaki.add_argument("--device", default="auto", choices=["auto", "cpu", "gpu"], help="gpu needs onnxruntime-gpu")
	args = ap.parse_args()

	try:
		with open(args.lyrics, encoding="utf-8-sig") as text:
			lyrics = text.readlines()
		renderize_voice(lyrics, args.midi, args.tempo, args.language, args.voice, args.destination_folder, args.pitch, args.backend,
		                args.yeismo, args.voicebank, args.steps, args.device)
	except (ValueError, OSError, RuntimeError) as error:
		sys.exit(f"midi2voice: {error}")


if __name__ == "__main__":
	main()
