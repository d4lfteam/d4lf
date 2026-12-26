from src.profiles.editor import searchable_combo


def test_contains_search_matches_inside_names(qapp) -> None:
    combo = searchable_combo(["Cold Damage", "Armor"], match_contains=True)
    completer = combo.completer()
    assert completer is not None
    completer.setCompletionPrefix("Damage")
    assert completer.completionCount() == 1
    assert completer.currentCompletion() == "Cold Damage"
