import os

BACKENDS = {"chiaki": ("female", "male", "idol", "hanami"), "lite": ("female", "male", "idol", "metal")}
LANGUAGES = ("english", "spanish")


def renderize_voice(lyrics, midi_path, tempo=None, lang="english", voice="female", out_folder=".", f0shift=0, backend="chiaki",
                    yeismo="sh", voicebank=None, steps=(10, 10, 10), device="auto"):
	"""Sing the lyrics (a list of lines) with the melody of a MIDI file and write voice.wav in out_folder.

	backend is chiaki (neural, better) or lite (no networks, much faster).
	tempo None means the MIDI tempo. voicebank, steps and device only apply to chiaki.
	"""
	if backend not in BACKENDS:
		raise ValueError(f"Unknown backend '{backend}'. Use one of: {', '.join(BACKENDS)}")
	if lang not in LANGUAGES:
		raise ValueError(f"Cannot sing in {lang}. Use one of: {', '.join(LANGUAGES)}")
	if voice not in BACKENDS[backend]:
		other = next((b for b in BACKENDS if voice in BACKENDS[b]), None)
		hint = f". Use the {other} backend (-b {other})" if other else ""
		raise ValueError(f"The {backend} backend does not have the voice '{voice}'{hint}")
	if voice == "hanami" and lang != "english":
		raise ValueError("hanami only sings in English")
	if tempo is not None and tempo <= 0:
		raise ValueError("Tempo must be positive")

	from .melody import melody
	from .song import octaves, phonetize, save
	from .voices import VOICES
	preset = VOICES[voice]
	notes, seconds = melody(midi_path, tempo)
	shift = f0shift + octaves(notes, preset.center)
	syls = phonetize(lyrics, [(a, b, key+shift) for a, b, key in notes], lang, yeismo)

	if voice == "hanami":
		from .hanami import sing
		audio = sing(syls, seconds, voicebank, steps, device)
	elif backend == "chiaki":
		from .chiaki import sing
		audio = sing(syls, seconds, preset, voicebank, steps, device)
	elif voice == "metal":
		from .metal import sing
		audio = sing(syls, seconds)
	else:
		from .lite import sing
		audio = sing(syls, seconds, preset, lang)
	os.makedirs(out_folder, exist_ok=True)
	save(os.path.join(out_folder, "voice.wav"), audio)
