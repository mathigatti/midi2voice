from collections import defaultdict

import pyphen

dic = pyphen.Pyphen(lang='en')

def tokenize(text, noteStarts):
	text = [line for line in text if cleanText(line).strip()]
	if not text:
		raise ValueError("Empty lyrics")
	new_text = "" 
	i = 0
	for n in notesPerVerse(noteStarts):
		verse = cleanText(text[i])
		new_text += "|".join(vocals(verse,n)) + "|"
		i = (i+1)%len(text)

	new_text = new_text.strip()
	return list(new_text.split("|"))

def notesPerVerse(noteStarts):
	"""Count the notes in every group of 8 beats, from the first bar with notes. noteStarts are in beats."""
	beats_per_verse = 8
	firstBar = int(noteStarts[0]/4)
	notesPerCompass = defaultdict(int)
	for start in noteStarts:
		notesPerCompass[int((start-4*firstBar)/beats_per_verse)] += 1
	return list(notesPerCompass.values())

continuation = "-"

def extendWord(text):
	for extensibleEnding in ["all","oh","ah","ad","as","at","al","a","e","i","o","u"]:
		if text.endswith(extensibleEnding) or text.endswith(extensibleEnding+continuation):
			if text.endswith(continuation):
				additional = continuation
			else:
				additional = ""

			if len(extensibleEnding) > 1:
				return text[:-1*len(extensibleEnding) + 1 - len(additional)] + continuation, extensibleEnding + additional
			else:
				return text, extensibleEnding
	return text, None

def findSmallers(silabas):
    smallers = -1
    min = float('inf')
    for i in range(len(silabas)-1):
        if min > len(silabas[i]) + len(silabas[i+1]):
            min = len(silabas[i]) + len(silabas[i+1])
            smallers = i
    return i

def silabas_word(text):
    # Words already split with hyphens keep that division.
    return (text if "-" in text else dic.inserted(text)).replace("-", continuation + "|").split("|")

def silabas_sentence(sentence):
    return sum([silabas_word(word) for word in sentence.split()],[])

def vocals(text,n):
	silabas = silabas_sentence(text)

	if len(silabas) == n:
	    return silabas
	elif len(silabas) < n:
	    if all([extendWord(silaba)[1] == None for silaba in silabas]):
	    	silabas += ["a"]	    	
	    index = len(silabas)-1
	    while(len(silabas) < n):
	        prevPart, extensiblePart = extendWord(silabas[index])
	        if extensiblePart:
	        	silabas = silabas[:index] + [prevPart, extensiblePart] + silabas[index+1:]
	        index = (index - 1) % len(silabas)         
	    return silabas
	else:
	    while(len(silabas) > n):
	        i = findSmallers(silabas)
	        silabas = silabas[:i] + [silabas[i] + silabas[i+1]] + silabas[i+2:]
	    return silabas     

def cleanText(text):
	text = text.lower()

	symbolsToDelete = '.,!?"'
	for symbol in symbolsToDelete:
		text = text.replace(symbol,"")

	return text
