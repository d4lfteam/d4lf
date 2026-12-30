import pytest

from src.importing import FilenamePart, ImportOptions, ImportRequest, assemble_profile_file_name


def test_import_request_strips_url() -> None:
    assert ImportRequest("  https://example.invalid/build\n").url == "https://example.invalid/build"


def test_import_options_include_charms_seals_and_all_filename_parts_by_default() -> None:
    options = ImportOptions()

    assert options.import_charms
    assert options.import_seals
    assert options.filename_parts == tuple(FilenamePart)


@pytest.mark.parametrize(
    ("parts", "expected"),
    [
        (
            {
                "source_name": "maxroll",
                "class_name": "Spiritborn",
                "build_header": "Touch of Death",
                "variant_name": "Pit Push",
            },
            "maxroll_spiritborn_touch_of_death_pit_push",
        ),
        (
            {"source_name": "d4builds", "class_name": "Barbarian", "build_header": "Bash Build - D4Builds"},
            "d4builds_barbarian_bash_build",
        ),
        (
            {"source_name": "d4builds", "class_name": "Barbarian", "build_header": "Bash Build · D4 Builds"},
            "d4builds_barbarian_bash_build",
        ),
        (
            {"source_name": "d4guides", "class_name": "Barbarian", "build_header": "Bash - Endgame"},
            "d4guides_barbarian_bash_endgame",
        ),
        (
            {"source_name": "mobalytics", "class_name": "Unknown", "build_header": "Whirlwind Leveling Barb"},
            "mobalytics_unknown_whirlwind_leveling_barb",
        ),
        (
            {
                "source_name": "d4builds",
                "class_name": "Paladin",
                "season_number": "12",
                "build_header": "Rob's Cpt. America (S12)",
                "variant_name": "Pit Push (Glasscannon)",
            },
            "d4builds_s12_paladin_robs_cpt_america_pit_push_glasscannon",
        ),
        (
            {
                "source_name": "maxroll",
                "class_name": "Sorcerer",
                "season_number": "12",
                "build_header": "S11 Crackling Energy Sorc",
            },
            "maxroll_s12_sorcerer_crackling_energy_sorc",
        ),
        (
            {
                "source_name": "maxroll",
                "class_name": "Spiritborn",
                "season_number": "Season 12",
                "build_header": "Season 12 Touch of Death - Maxroll",
                "variant_name": "Pit Push",
                "filename_parts": (FilenamePart.SOURCE, FilenamePart.BUILD_TITLE, FilenamePart.VARIANT),
            },
            "maxroll_touch_of_death_pit_push",
        ),
        ({"source_name": "", "filename_parts": (FilenamePart.CLASS,)}, "unknown"),
        ({"source_name": "d4builds", "build_header": "Bash Build", "filename_parts": ()}, "imported"),
    ],
)
def test_assemble_profile_file_name(parts, expected: str) -> None:
    assert assemble_profile_file_name(**parts) == expected
