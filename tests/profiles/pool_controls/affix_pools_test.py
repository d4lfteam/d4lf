import pytest

from src.game_data import GameCatalog
from src.profiles import AffixFilterCountModel, AffixFilterModel
from src.profiles.editor import IgnoreScrollWheelSpinBox
from src.profiles.pool_controls import AffixPoolSection, AffixPoolWidget, affix_pools


def _pool() -> AffixFilterCountModel:
    return AffixFilterCountModel(count=[AffixFilterModel(name="movement_speed")], min_count=1)


def test_affixes_and_counts_stay_aligned_with_the_pool(qapp, click) -> None:
    pool = _pool()
    widget = AffixPoolWidget(pool, "affix")
    min_count, max_count = widget.findChildren(IgnoreScrollWheelSpinBox)
    assert (min_count.value(), max_count.value()) == (1, 99)
    min_count.setValue(2)
    max_count.setValue(3)
    assert (pool.min_count, pool.max_count) == (2, 3)

    click(widget, "Add Affix")
    assert widget.affix_list.count() == len(pool.count) == 2

    widget.affix_list.setCurrentRow(0)
    click(widget, "Remove Affix")
    assert [affix.name for affix in pool.count] == [next(iter(GameCatalog().affix_dict))]
    assert [affix_widget.affix for affix_widget in widget.affix_widgets()] == pool.count


@pytest.mark.parametrize(
    ("kind", "names"), [("affix", "affix_dict"), ("charm", "charm_affix_dict"), ("seal", "seal_affix_dict")]
)
def test_added_and_removed_pools_keep_config_aligned(qapp, monkeypatch, kind, names) -> None:
    default, existing = list(getattr(GameCatalog(), names))[:2]
    pools = [AffixFilterCountModel(count=[existing])]
    section = AffixPoolSection("Affix Pool", pools, kind)
    changes = []
    section.greater_changed.connect(lambda: changes.append(True))

    section.add_pool()
    assert [pool.count[0].name for pool in pools] == [existing, default]
    assert (pools[1].min_count, pools[1].max_count) == (1, 3)

    selected: list[int] = []
    monkeypatch.setattr(affix_pools, "select_to_delete", lambda *_args: selected)
    section.remove_pools()
    assert (len(pools), changes) == (2, [])
    selected.append(0)
    added = pools[1]
    section.remove_pools()
    assert pools == [added]
    assert [container.title for container, _ in section._entries] == ["Count 0"]
    assert changes == [True]


def test_convert_to_min_percent_loads_collapsed_pools(qapp) -> None:
    pools = [_pool()]
    section = AffixPoolSection("Affix Pool", pools, "affix")

    section.convert_to_min_percent(80)

    assert pools[0].count[0].min_percent_of_affix == 80
    assert section.content_widget.isHidden()
