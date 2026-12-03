# Tribute filter uses single-object semantics with OR between name and rarity

`Tributes:` is one object with a `name` list and a `rarity` list. A tribute is kept when its name or its rarity is
listed; an omitted key is not evaluated. `Tributes: {}` keeps nothing; only an absent `Tributes:` key keeps all tributes.
Old list-shaped `Tributes:` are merged into one object on load.

OR matches user expectation (`name: [harmony], rarity: [legendary]` keeps all harmony and all legendary tributes) and
mirrors sigil whitelist/blacklist semantics. AND was rejected as surprising; supporting both object and list shapes was
rejected as permanent schema complexity for no added expressiveness.
