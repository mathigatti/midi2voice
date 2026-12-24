"""Write the MusicXML score that Sinsy needs, from a MIDI melody and its lyrics."""
import re
from xml.sax.saxutils import escape

import mido
from pypinyin import lazy_pinyin

from .lyrics_tokenizer import cleanText, silabas_sentence, tokenize
from .melody import melody

DIVISIONS = 12  # per quarter note: fits sixteenths (3) and eighth triplets (4)
STEPS = [("C", 0), ("C", 1), ("D", 0), ("D", 1), ("E", 0), ("F", 0), ("F", 1), ("G", 0), ("G", 1), ("A", 0), ("A", 1), ("B", 0)]


def midi2xml(lyrics, midi_path, xml_path, tempo=80, lang="english"):
	# At 60 BPM one second is one quarter note.
	notes, _ = melody(midi_path, 60)
	syllables = sinsy_syllables(lyrics, notes, midi_path, lang)
	with open(xml_path, "w", encoding="utf-8") as f:
		f.write(score(quantize(notes), syllables, tempo, *time_signature(midi_path)))


def sinsy_syllables(lyrics, notes, midi_path, lang):
	if lang == "mandarin":
		return mandarin_pinyin(lyrics)
	if lang == "japanese":
		return list("".join("".join(lyrics).split()))
	if lang == "spanish":
		return spanish_kana(lyrics, midi_path)
	syllables = silabas_sentence(cleanText(" ".join(lyrics)))
	if len(syllables) == len(notes):
		return syllables
	return tokenize(lyrics, [start for start, _, _ in notes])


def mandarin_pinyin(lyrics):
	"""Sinsy only pronounces Mandarin written in pinyin. Lyrics already in pinyin need spaces between syllables."""
	return [s for line in lyrics for s in lazy_pinyin(line, errors=lambda text: re.findall("[a-zü]+", text.lower()))]


def spanish_kana(lyrics, midi_path):
	from .spanish import align, kana, phonetize
	notes, _ = melody(midi_path)
	result = []
	for before, vowel, after, ns in phonetize(align(lyrics, notes)):
		result += [kana(before, vowel, after)] + ["ー"]*(len(ns)-1)
	return result


def time_signature(midi_path):
	for msg in mido.merge_tracks(mido.MidiFile(midi_path).tracks):
		if msg.type == "time_signature":
			return msg.numerator, msg.denominator
	return 4, 4


def snap(beats):
	units = beats*DIVISIONS
	return min((round(units/3)*3, round(units/4)*4), key=lambda grid: abs(grid-units))


def quantize(notes):
	result = []
	for i, (start, end, key) in enumerate(notes):
		start = max(snap(start), result[-1][1] if result else 0)
		end = max(snap(end), start+1)
		if i+1 < len(notes):
			end = max(min(end, snap(notes[i+1][0])), start+1)
		result.append((start, end, key))
	return result


def note_xml(length, key=None, tie_start=False, tie_stop=False, lyric=""):
	if key is None:
		return f"<note><rest/><duration>{length}</duration><voice>1</voice></note>\n"
	step, alter = STEPS[key % 12]
	ties = [kind for kind, present in (("stop", tie_stop), ("start", tie_start)) if present]
	return (f"<note><pitch><step>{step}</step>{'<alter>1</alter>' if alter else ''}<octave>{key//12-1}</octave></pitch>"
	        f"<duration>{length}</duration>" + "".join(f'<tie type="{t}"/>' for t in ties) + "<voice>1</voice>"
	        + (f"<notations>{''.join(f'<tied type={chr(34)}{t}{chr(34)}/>' for t in ties)}</notations>" if ties else "")
	        + lyric + "</note>\n")


def lyrics_xml(syllables, count):
	"""One lyric per note. A syllable ending in '-' continues in the next one."""
	result = []
	inside = False
	for i in range(count):
		text = syllables[i % len(syllables)]
		more = text.endswith("-")
		kind = ("middle" if inside else "begin") if more else ("end" if inside else "single")
		inside = more
		result.append(f"<lyric><syllabic>{kind}</syllabic><text>{escape(text[:-1] if more else text)}</text></lyric>")
	return result


def score(notes, syllables, tempo, beats=4, beat_type=4):
	if not syllables:
		raise ValueError("Empty lyrics")
	bar = DIVISIONS*4*beats//beat_type
	bars = [""]
	now = 0

	def add(end, **note):
		nonlocal now
		start = now
		while now < end:
			stop = min(end, (now//bar+1)*bar)
			tied = {} if "key" not in note else dict(
				key=note["key"], tie_start=stop < end, tie_stop=now > start, lyric=note["lyric"] if now == start else "")
			bars[-1] += note_xml(stop-now, **tied)
			now = stop
			if now % bar == 0:
				bars.append("")

	for (start, end, key), lyric in zip(notes, lyrics_xml(syllables, len(notes))):
		add(start)
		add(end, key=key, lyric=lyric)
	if now % bar:
		add((now//bar+1)*bar)
	bars.pop()

	head = (f"<attributes><divisions>{DIVISIONS}</divisions><key><fifths>0</fifths></key>"
	        f"<time><beats>{beats}</beats><beat-type>{beat_type}</beat-type></time>"
	        "<clef><sign>G</sign><line>2</line></clef></attributes>\n"
	        f'<direction placement="above"><direction-type><metronome><beat-unit>quarter</beat-unit><per-minute>{tempo}</per-minute>'
	        f'</metronome></direction-type><sound tempo="{tempo}"/></direction>\n')
	measures = "".join(f'<measure number="{i+1}">\n{head if i == 0 else ""}{content}</measure>\n' for i, content in enumerate(bars))
	return ('<?xml version="1.0" encoding="UTF-8"?>\n'
	        '<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 2.0 Partwise//EN" "http://www.musicxml.org/dtds/partwise.dtd">\n'
	        '<score-partwise version="2.0">\n<part-list><score-part id="P1"><part-name>Voice</part-name></score-part></part-list>\n'
	        f'<part id="P1">\n{measures}</part>\n</score-partwise>\n')
