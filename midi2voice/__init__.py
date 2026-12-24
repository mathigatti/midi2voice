import os
import sys

BACKENDS = {"chiaki": ("english", "spanish"), "sinsy": ("english", "spanish", "japanese", "mandarin")}


def load_sinsy():
	try:
		from . import midi2xml, sinsy
	except ModuleNotFoundError as error:
		if error.name not in ("requests", "pyphen", "pypinyin"):
			raise
		raise RuntimeError(f"The legacy sinsy backend needs the '{error.name}' package. Install its dependencies with: "
		                   "pip install requests Pyphen pypinyin") from error
	return midi2xml.midi2xml, sinsy


def renderize_voice(lyrics, midi_path, tempo=None, lang="english", gender="female", voiceindex=0, out_folder=".", vibpower=1, f0shift=0, synalpha=0.55,
                    backend="chiaki", voicebank=None, yeismo="sh", steps=(10, 10, 10), device="auto"):
	"""Sing the lyrics (a list of lines) with the melody of a MIDI file and write voice.wav in out_folder.

	backend is chiaki (offline) or sinsy (legacy, uploads the score to sinsy.jp).
	tempo None means the MIDI tempo for chiaki and 80 for sinsy.
	voiceindex, vibpower and synalpha only apply to sinsy; voicebank, yeismo, steps and device only to chiaki.
	"""
	if backend not in BACKENDS:
		raise ValueError(f"Unknown backend '{backend}'. Use one of: {', '.join(BACKENDS)}")
	if lang not in BACKENDS[backend]:
		hint = ". Use the legacy sinsy backend (-b sinsy)" if lang in BACKENDS["sinsy"] else ""
		raise ValueError(f"The {backend} backend does not sing in {lang}{hint}")
	if backend == "chiaki" and gender != "female":
		raise ValueError("CHiAKi is a female voice. For male voices use the legacy sinsy backend (-b sinsy)")
	if tempo is not None and tempo <= 0:
		raise ValueError("Tempo must be positive")

	os.makedirs(out_folder, exist_ok=True)
	wav_path = os.path.join(out_folder, "voice.wav")

	if backend == "chiaki":
		from .chiaki import render
		render(lyrics, midi_path, wav_path, voicebank, lang, tempo, f0shift, yeismo, steps, device)
		return

	midi2xml, sinsy = load_sinsy()
	sinsy.voice_code(lang, gender, voiceindex)
	print("Using Sinsy: the score is uploaded to sinsy.jp", file=sys.stderr)
	xml_path = os.path.join(out_folder, "voice.xml")
	midi2xml(lyrics, midi_path, xml_path, 80 if tempo is None else tempo, lang)
	sinsy.sinsy_request(xml_path, wav_path, lang, gender, voiceindex, vibpower, f0shift, synalpha)
