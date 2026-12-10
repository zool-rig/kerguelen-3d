class_name KeyNames
## Noms lisibles des touches d'une action de l'InputMap, selon la disposition du clavier.


## Touche de la première InputEventKey de l'action, telle qu'imprimée sur le clavier
## de l'utilisateur (« & » sur AZERTY, « 1 » sur QWERTY, « F2 »…) ; "" si aucune.
static func key_text(action: StringName) -> String:
	if not InputMap.has_action(action):
		return ""
	for event in InputMap.action_get_events(action):
		if event is InputEventKey:
			var key: Key = event.physical_keycode
			if DisplayServer.get_name() != "headless":  # pas de disposition clavier sans affichage
				key = DisplayServer.keyboard_get_label_from_physical(key)
			# touche imprimable : son code est le caractère (Unicode) ; sinon son nom (Space, F2…)
			if KEY_SPACE < key and key < KEY_SPECIAL:
				return String.chr(key).to_lower()
			return OS.get_keycode_string(key)
	return ""
