"""Legacy backend: sing with the sinsy.jp web service. The score is uploaded to their server."""
import requests

SINSY_URL = "https://sinsy.sp.nitech.ac.jp/api/synthesize"

voices_ids = {
	"english":
		{"female": ["f00002e_dnn_beta5", "f00002e"], "male": ["m00003e_beta"]},
	"japanese":
		{"female": ["f00001j_dnn_beta5", "f00002j_dnn_beta5", "f01018j_dnn_beta5", "f00001j", "f00002j", "f00004j_beta", "f00005j", "f01027j_dnn_beta5"],
		 "male": ["m01083j_dnn_beta5", "m01083j"]},
	"mandarin":
		{"female": ["f00002m"], "male": []}
}
# Sinsy has no Spanish voice: the lyrics are approximated in katakana.
voices_ids["spanish"] = voices_ids["japanese"]


def voice_code(lang="english", gender="female", index=0):
	options = voices_ids[lang][gender]
	if not 0 <= index < len(options):
		raise ValueError(f"There are {len(options)} {gender} {lang} voices on Sinsy, voice index {index} does not exist")
	return options[index]


def sinsy_request(xml_file_path, wav_path, lang="english", gender="female", voiceindex=0, vibpower=1, f0shift=0, synalpha=0.55):
	params = {"voice_name": voice_code(lang, gender, voiceindex), "alpha": synalpha, "vibpow": vibpower, "f0shift": f0shift}
	with open(xml_file_path, "rb") as score:
		r = requests.post(SINSY_URL, params=params, files={"score": ("score.xml", score, "text/xml")}, timeout=300)
	if not r.ok:
		raise RuntimeError(f"Sinsy error {r.status_code}: {r.text[:500]}")
	result = r.json()
	url = (result.get("links") or {}).get("wav") or (result.get("files") or {}).get("resultWav")
	if not url:
		raise RuntimeError(f"Sinsy returned no wav file: {r.text[:500]}")
	wav = requests.get(requests.compat.urljoin(SINSY_URL, url), timeout=120)
	wav.raise_for_status()
	with open(wav_path, "wb") as f:
		f.write(wav.content)
