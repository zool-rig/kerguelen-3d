
const FOLDED_CHARS := {
	"é": "e",
	"è": "e",
	"ê": "e",
	"î": "i",
	"ï": "i",
	"â": "a",
	"à": "a",
	"ÿ": "y",
	"ç": "c",
	"ô": "o",
	"ö": "o",
	"’": "'",
}


static func fold(text: String) -> String:
	var new_text := text.to_lower()
	for from_ in FOLDED_CHARS:
		new_text = new_text.replace(from_, FOLDED_CHARS[from_])
	return new_text
