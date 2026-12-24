import argparse
import sys

from . import BACKENDS, renderize_voice


def main():
	ap = argparse.ArgumentParser(prog="midi2voice", description="Singing synthesis from a MIDI file and its lyrics")
	ap.add_argument("-l", "--lyrics", required=True, help="Path to txt file containing the lyrics")
	ap.add_argument("-m", "--midi", required=True, help="Path to midi file")
	ap.add_argument("-lang", "--language", default="english", choices=BACKENDS["sinsy"], help="Language of the voice")
	ap.add_argument("-b", "--backend", default="chiaki", choices=list(BACKENDS),
	   help="chiaki sings offline in english and spanish. sinsy is the legacy backend, it uploads the score to sinsy.jp. Default: chiaki")
	ap.add_argument("-g", "--gender", default="female", choices=["female", "male"], help="Gender voice")
	ap.add_argument("-t", "--tempo", type=int, help="Song tempo in BPMs. Default: the MIDI tempo with chiaki, 80 with sinsy")
	ap.add_argument("-p", "--pitch", default=0, type=int, help="Pitch shift, in half tones. Integer: [-24, 24]")
	ap.add_argument("-d", "--destination_folder", default=".", help="Destination folder")

	sinsy = ap.add_argument_group("legacy sinsy options")
	sinsy.add_argument("-i", "--voiceindex", type=int,
	   help="Each language has different voices, for example japanese has 8 different female voices at the moment, mandarin only one. Default: 0")
	sinsy.add_argument("-s", "--synalpha", type=float, help="Gender parameter. Float: [-0.8, 0.8]. Default: 0.55")
	sinsy.add_argument("-v", "--vibpower", type=float, help="Vibrato intensity. Float: [0, 2]. Default: 1")

	chiaki = ap.add_argument_group("chiaki options")
	chiaki.add_argument("--voicebank", help="CHiAKi voicebank folder. By default it is downloaded once")
	chiaki.add_argument("--yeismo", default="sh", choices=["sh", "zh", "y", "jh"], help="Spanish y/ll. sh is rioplatense, y is neutral")
	chiaki.add_argument("--steps", type=int, nargs=3, default=(10, 10, 10), metavar=("PITCH", "VARIANCE", "ACOUSTIC"),
	   help="Sampling steps. Fewer is faster. Default: 10 10 10")
	chiaki.add_argument("--device", default="auto", choices=["auto", "cpu", "gpu"], help="gpu needs onnxruntime-gpu")
	args = ap.parse_args()

	defaults = {"voiceindex": 0, "vibpower": 1, "synalpha": 0.55}
	given = [name for name in defaults if getattr(args, name) is not None]
	if args.backend == "chiaki" and given:
		print(f"Warning: {', '.join(given)} only applies to sinsy (-b sinsy)", file=sys.stderr)
	only_sinsy = {name: getattr(args, name) if name in given else value for name, value in defaults.items()}

	try:
		with open(args.lyrics, encoding="utf-8-sig") as text:
			lyrics = text.readlines()
		renderize_voice(lyrics, args.midi, args.tempo, args.language, args.gender, out_folder=args.destination_folder, f0shift=args.pitch,
		                backend=args.backend, voicebank=args.voicebank, yeismo=args.yeismo, steps=args.steps, device=args.device, **only_sinsy)
	except (ValueError, OSError, RuntimeError) as error:
		sys.exit(f"midi2voice: {error}")


if __name__ == "__main__":
	main()
