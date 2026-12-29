import re
from dataclasses import dataclass
from functools import cache
from typing import TYPE_CHECKING, TypedDict, cast

from src.tools.data_generation.common import (
    STRING_LISTS,
    load_json_file,
    remove_apostrophes,
    remove_content_in_braces,
    string_list_map,
    write_catalog,
)
from src.tools.data_generation.constants import (
    CROWD_CONTROL_LOCALISATION_IDS,
    CROWD_CONTROL_TYPES,
    CROWD_CONTROLLED_LOCALISATION_IDS,
    CROWD_CONTROLLED_TYPES,
    DAMAGE_LOCALISATION_IDS,
    DAMAGE_TYPES,
    DOT_LOCALISATION_IDS,
    DOT_SUB_LOCALISATION_IDS,
    DOT_TYPES,
    EXCLUDED_SEAL_AFFIX_KEYS,
    EXPECTED_MISSING_AFFIX_LOCALISATIONS,
    LOCALISATION_ID_RENAMES,
    NECRO_PET_LOCALISATION_IDS,
    NECRO_PET_NAMES,
    POWER_LOCALISATION_IDS,
    POWER_SUB_LOCALISATION_IDS,
    RESISTANCE_TYPES,
    RESOURCE_LOCALISATION_IDS,
    RESOURCE_TYPES,
    SHAPESHIFT_FORMS,
    SKILL_TAG_LOCALISATION_IDS,
    SKILL_TAG_SUB_LOCALISATION_IDS,
    WEAPON_TYPE_LOCALISATION_IDS,
)

if TYPE_CHECKING:
    from pathlib import Path

SHORT_AFFIX_DESCRIPTION_LENGTH = 2


class AffixFormula(TypedDict):
    value: str


class AffixAttribute(TypedDict):
    __eAttribute_name__: str | None
    nParam: int
    szAttributeFormula: AffixFormula


class AffixAttributeEntry(TypedDict):
    tAttribute: AffixAttribute


class AffixData(TypedDict):
    eMagicType: int
    ptItemAffixAttributes: list[AffixAttributeEntry]


class AffixContext:
    def __init__(self, d4data_dir: Path) -> None:
        self.string_lists = d4data_dir / STRING_LISTS
        core_toc = cast("dict[str, dict[str, str]]", load_json_file(d4data_dir / "json/base/CoreTOC.dat.json"))
        gbid = cast("dict[str, dict[str, list[str]]]", load_json_file(d4data_dir / "json/GBID.json"))
        self.powers = {int(sno): name for sno, name in core_toc["29"].items()}
        self.weapon_types = {int(sno) % 2**32: name for sno, name in core_toc["116"].items()}
        self.skill_categories = {int(sno) % 2**32: names[0] for sno, names in gbid["56"].items()}
        self.attribute_descriptions = self._strings("AttributeDescriptions")
        self.attribute_prefixes = {label.split("#")[0] for label in self.attribute_descriptions if "#" in label}
        skill_tags = self._strings("SkillTags")
        ui_tooltips = self._strings("UIToolTips")
        skill_tag_labels = {sno: f"{category}_TagName" for sno, category in self.skill_categories.items()}
        # Localisation IDs, their parameter labels and the strings holding the label texts. The first match wins.
        self.label_sources = (
            (SKILL_TAG_LOCALISATION_IDS, skill_tag_labels, skill_tags),
            (RESOURCE_LOCALISATION_IDS, RESOURCE_TYPES, skill_tags),
            (DAMAGE_LOCALISATION_IDS, DAMAGE_TYPES, ui_tooltips),
            (CROWD_CONTROLLED_LOCALISATION_IDS, CROWD_CONTROLLED_TYPES, ui_tooltips),
            (CROWD_CONTROL_LOCALISATION_IDS, CROWD_CONTROL_TYPES, ui_tooltips),
            (WEAPON_TYPE_LOCALISATION_IDS, self.weapon_types, self._strings("ItemRequirements")),
            (DOT_LOCALISATION_IDS, DOT_TYPES, ui_tooltips),
            (NECRO_PET_LOCALISATION_IDS, NECRO_PET_NAMES, self._strings("NecromancerArmy")),
            ({"Damage_Percent_Bonus_Per_Shapeshift_Form"}, SHAPESHIFT_FORMS, ui_tooltips),
        )

    def _strings(self, name: str) -> dict[str, str]:
        return string_list_map(self.string_lists / f"{name}.stl.json")


@dataclass
class ResolvedAttribute:
    localisation_id: str
    parameter: int
    formula: str


def _resolve_localisation_id(localisation_id: str, parameter: int, context: AffixContext) -> str:
    if localisation_id in context.attribute_prefixes:
        labels: dict[int, str] = {}
        if localisation_id in POWER_SUB_LOCALISATION_IDS:
            labels = context.powers
        elif localisation_id in SKILL_TAG_SUB_LOCALISATION_IDS:
            labels = context.skill_categories
        elif localisation_id == "Primary_Resource_Gain_Bonus_Percent_Per_Weapon_Requirement":
            labels = context.weapon_types
        elif localisation_id == "Resistance":
            labels = RESISTANCE_TYPES
        elif localisation_id in DOT_SUB_LOCALISATION_IDS:
            labels = {0: "Physical", 1: "Fire", 4: "Poison", 5: "Shadow"}
        else:
            print(f"WARNING: Sub localisation data available but rules not set for {localisation_id}.")
        if parameter in labels:
            sub_localisation_id = f"{localisation_id}#{labels[parameter]}"
            if sub_localisation_id in context.attribute_descriptions:
                localisation_id = sub_localisation_id
    return LOCALISATION_ID_RENAMES.get(localisation_id, localisation_id)


def replace_numeric_value_placeholders(description: str) -> str:
    description = re.sub(r"\[([^%]+?)\]", "#", description)
    description = re.sub(r"\[(.+?)\]", "#%", description)
    description = re.sub(r"\+\{(?:VALUE1|vALUE2)\}", "+#", description)
    description = re.sub(r"\{(?:VALUE2|s1|s2)\}", "#", description)
    description = re.sub(
        r"\{(?:icon:bullet|c_important|c_label|c_legendary|c_number|c:FFf74444|/c|/?u|/?i)\}", "", description
    )
    return description.replace("{d}", " ").replace("|2", "")


@cache
def _power_name(string_lists: Path, power_id: str) -> str:
    power_string_file = string_lists / f"Power_{power_id}.stl.json"
    if not power_string_file.exists():
        print(f"WARNING: Could not find file named {power_string_file} in d4data.")
        return ""
    return string_list_map(power_string_file).get("name", "")


def _replace_parameter_placeholder(description: str, attribute: ResolvedAttribute, context: AffixContext) -> str:
    base_id = attribute.localisation_id.split("#", maxsplit=1)[0]
    if base_id in POWER_LOCALISATION_IDS:
        power_id = context.powers.get(attribute.parameter, "")
        if power_id and "{" in description and (name := _power_name(context.string_lists, power_id)):
            return description.replace("{VALUE1}", name).replace("{vALUE1}", name)
        return description
    for localisation_ids, labels, strings in context.label_sources:
        if base_id in localisation_ids:
            value = strings.get(labels.get(attribute.parameter, ""), "")
            return description.replace("{VALUE1}", value) if value else description
    return description


def _attributes_description(affix_name: str, entries: list[AffixAttributeEntry], context: AffixContext) -> str:
    attributes: list[ResolvedAttribute] = []
    description = ""
    for attribute in (entry["tAttribute"] for entry in entries):
        # d4data leaves some attribute names empty.
        if (name := attribute["__eAttribute_name__"]) is None:
            continue
        parameter = attribute["nParam"] % 2**32
        localisation_id = _resolve_localisation_id(name, parameter, context)
        attributes.append(ResolvedAttribute(localisation_id, parameter, attribute["szAttributeFormula"]["value"]))
        localisation = context.attribute_descriptions.get(localisation_id, "")
        if not localisation and (affix_name, localisation_id) not in EXPECTED_MISSING_AFFIX_LOCALISATIONS:
            print(f"WARNING: ({affix_name}) Localisation id {localisation_id} not found.")
        if description != localisation:
            description += localisation

    description = replace_numeric_value_placeholders(description)
    previous_id = None
    for attribute in attributes:
        if attribute.localisation_id == previous_id:
            break
        previous_id = attribute.localisation_id
        if previous_id == "Weapon_On_Hit_Percent_Bleed_Proc_Chance_Combined":
            for index, value in enumerate(attributes, start=1):
                description = description.replace(f"{{VALUE{index}}}", value.formula)
        else:
            description = _replace_parameter_placeholder(description, attribute, context)
    return description


def normalise_affix_description(description: str) -> tuple[str, str] | None:
    desc = remove_apostrophes(description.lower().strip()).replace(".", "").replace("lighting", "lightning")
    desc = remove_content_in_braces(desc).removeprefix("x ")
    if len(desc) <= SHORT_AFFIX_DESCRIPTION_LENGTH:
        return None
    return desc.replace(",", "").replace(" ", "_"), desc


def is_excluded_seal_affix(key: str) -> bool:
    return (
        key in EXCLUDED_SEAL_AFFIX_KEYS
        or (key.startswith("while_at_least_") and "_charms_equipped_" in key)
        or "_charm_equipped_" in key
    )


def _affix_description(affix_file: Path, catalog: str, context: AffixContext) -> str:
    affix_name = affix_file.name.split(".")[0]
    affix_data = cast("AffixData", load_json_file(affix_file))
    is_regular = affix_data["eMagicType"] == 0
    if not is_regular and catalog != "seals_affixes":
        return ""
    if (
        affix_name.startswith("zz")
        or ("_Resistance_" in affix_name and "_Dual_" in affix_name)
        or affix_name.casefold() == "2hstaff_unique_af_001_int_decrease"
    ):
        return ""
    string_list_file = context.string_lists / f"Affix_{affix_name}.stl.json"
    if catalog != "affixes" and string_list_file.exists():
        description = string_list_map(string_list_file).get("Desc", "")
        if description:
            return description
    if not is_regular:
        return ""
    return _attributes_description(affix_name, affix_data["ptItemAffixAttributes"], context)


def generate_affixes(d4data_dir: Path) -> int:
    context = AffixContext(d4data_dir)
    catalogs: dict[str, dict[str, str]] = {"affixes": {}, "seals_affixes": {}, "charms_affixes": {}}
    affix_files = sorted(d4data_dir.glob("json/base/meta/Affix/*.json", case_sensitive=False))
    for affix_file in affix_files:
        catalog = "affixes"
        if affix_file.name.startswith("Talisman_SealAffix_"):
            catalog = "seals_affixes"
        elif affix_file.name.startswith("Talisman_Charm_"):
            catalog = "charms_affixes"
        normalised = normalise_affix_description(_affix_description(affix_file, catalog, context))
        if normalised is None:
            continue
        key, value = normalised
        if catalog != "seals_affixes" or not is_excluded_seal_affix(key):
            catalogs[catalog][key] = value

    for name, data in catalogs.items():
        write_catalog(name, data)
    return len(affix_files)
