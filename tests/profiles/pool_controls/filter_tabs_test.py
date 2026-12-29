from src.profiles import DynamicSealFilterModel, SealFilterModel
from src.profiles.charm_seal import SealsTab
from src.profiles.pool_controls import filter_tabs


def test_duplicate_names_are_dropped_with_a_warning(qapp, warning) -> None:
    first, second, duplicate = SealFilterModel(), SealFilterModel(), SealFilterModel(min_greater_affix_count=2)
    models = [DynamicSealFilterModel(root={"a": first, "b": second}), DynamicSealFilterModel(root={"a": duplicate})]
    tabs = SealsTab(models)

    tabs.load()

    warning.assert_called_once()
    assert "rename a" in warning.call_args.args[2]
    assert tabs.tab_names() == ["a", "b"]
    assert [model.root for model in models] == [{"a": first}, {"b": second}]
    assert models[0].root["a"] is first


def test_bulk_actions_update_editors_unless_cancelled(qapp, monkeypatch, click) -> None:
    configs = [SealFilterModel(affix_pool=[{"count": ["damage"]}]) for _ in range(2)]
    tabs = SealsTab([DynamicSealFilterModel(root={"a": configs[0], "b": configs[1]})])
    tabs.load()

    for answer, greater, percents in ((None, 0, [0, 0]), (3, 3, [3, 0])):
        monkeypatch.setattr(filter_tabs, "ask_number", lambda *_args, answer=answer, **_kwargs: answer)
        click(tabs, "Set All Min GAs (Excludes Auto Synced Items)")
        click(tabs, "Convert All To Min %")
        assert [config.min_greater_affix_count for config in configs] == [greater, greater]
        assert [config.affix_pool[0].count[0].min_percent for config in configs] == percents
