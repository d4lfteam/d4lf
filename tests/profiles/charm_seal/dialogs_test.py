import pytest

from src.game_data import GameCatalog
from src.profiles.charm_seal.dialogs import CreateCharmOrSeal


@pytest.mark.parametrize("is_charm", [True, False])
def test_new_pool_uses_matching_affix_catalog(qapp, is_charm) -> None:
    pool = CreateCharmOrSeal([], is_charm=is_charm).default_pool()
    catalog = GameCatalog()
    assert pool.count[0].name in (catalog.charm_affix_dict if is_charm else catalog.seal_affix_dict)
    assert (pool.min_count, pool.max_count) == (1, 3)
