import pytest

from src.profiles import ProfileDocumentStore, ProfileModel, ProfileValidationError, ProfileYamlError


@pytest.fixture
def store(tmp_path) -> ProfileDocumentStore:
    return ProfileDocumentStore(profiles_dir=tmp_path, full_dump=False)


def test_load_derives_profile_name_from_file_stem(store) -> None:
    path = store.profiles_dir / "storm_claw.yaml"
    path.write_text("AspectUpgrades:\n- accelerating\n", encoding="utf-8")

    loaded = store.load(path)

    assert loaded.path == path
    assert loaded.profile == ProfileModel(name="storm claw", AspectUpgrades=["accelerating"])


def test_save_new_normalizes_file_name_and_owns_yaml_format(store) -> None:
    profile = ProfileModel(
        name="display name",
        Affixes=[{"On": {"item_type": ["ring"], "affix_pool": [{"count": [{"name": "strength"}]}]}}],
        AspectUpgrades=["snowveiled", "accelerating"],
    )

    document = store.prepare_new(file_name="Rob's Cpt. America", profile=profile)
    profile.aspect_upgrades.clear()
    saved = store.save_new(document, source="https://example.invalid")

    assert saved.file_name == "Robs_Cpt_America"
    assert saved.path == store.profiles_dir / "Robs_Cpt_America.yaml"
    saved_yaml = saved.path.read_text(encoding="utf-8")
    assert "# https://example.invalid\n" in saved_yaml
    assert "{name: strength}" in saved_yaml
    assert "aspect_upgrades:\n- accelerating\n- snowveiled\n" in saved_yaml
    assert store.load(saved.path).profile.affixes == profile.affixes


def test_save_new_without_overwrite_keeps_existing_files(store) -> None:
    document = store.prepare_new(file_name="build", profile=ProfileModel(name="b"))
    saved = [store.save_new(document, source=source, overwrite=False) for source in ("first", "second", "third")]
    assert [result.file_name for result in saved] == ["build", "build_2", "build_3"]
    assert [result.path.read_text(encoding="utf-8").splitlines()[0] for result in saved] == [
        "# first",
        "# second",
        "# third",
    ]


def test_save_existing_writes_loaded_path_and_preserves_original_backup_once(store) -> None:
    path = store.profiles_dir / "custom_name.yml"
    path.write_text("AspectUpgrades:\n- accelerating\n", encoding="utf-8")
    loaded = store.load(path)

    for upgrades in (["snowveiled"], ["accelerating", "snowveiled"]):
        profile = ProfileModel(name="custom name", AspectUpgrades=upgrades)
        store.save_existing(loaded=loaded, profile=profile, source="custom", backup_original=True)

    saved_yaml = path.read_text(encoding="utf-8")
    assert saved_yaml.startswith("# custom\n")
    assert "aspect_upgrades:\n- accelerating\n- snowveiled\n" in saved_yaml
    backup_path = store.profiles_dir / "backups" / "custom_name_original.yaml"
    assert backup_path.read_text(encoding="utf-8") == "AspectUpgrades:\n- accelerating\n"


MISPLACED_GREATER_COUNT = """\
Affixes:
- Ring:
    itemType: [ring]
    affixPool:
    - count:
      - {name: strength}
      minGreaterAffixCount: 1
"""


@pytest.mark.parametrize(
    ("text", "error", "message"),
    [
        (MISPLACED_GREATER_COUNT, ProfileValidationError, "Move minGreaterAffixCount out of the affix pool"),
        ("AspectUpgrades: [unknown]\n", ProfileValidationError, "do not exist in our data: unknown"),
        ("- accelerating\n", ProfileValidationError, "must be a YAML mapping"),
        ("Affixes: [\n", ProfileYamlError, "Error in the YAML file"),
        ("", ProfileYamlError, "Empty YAML file"),
        ("Affixes:\n- Ring:\n    minPower: 700\n    minPower: 800\n", ProfileYamlError, "Duplicate 'minPower' key"),
    ],
)
def test_load_explains_invalid_documents_and_names_the_file(store, text, error, message) -> None:
    path = store.profiles_dir / "broken.yaml"
    path.write_text(text, encoding="utf-8")

    with pytest.raises(error, match=message) as exc_info:
        store.load(path)

    assert str(path) in str(exc_info.value)
