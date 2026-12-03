# Sigil rarity derived from the sigils.json rarities map

The game does not expose sigil rarity, so it is derived from the first sigil affix found in `sigils.json["rarities"]`.
If none resolves, the rarity is unknown and logged at debug level.

A sigil `rarity` filter is ORed with the whitelist: a sigil matches when its rarity is listed or a whitelist rule
matches. Blacklist rules still exclude, subject to priority. An unknown rarity never matches the rarity selector, so gaps
in the map cannot leak unwanted sigils but also do not block explicit whitelist matches.
