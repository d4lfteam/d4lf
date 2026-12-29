import logging
import re
from typing import TYPE_CHECKING

from src.game_data import ItemRarity, ItemType
from src.importing.filters import affix_dict_for_item_type, match_to_enum
from src.item import Affix, AffixType
from src.perception import clean_str, closest_match, correct_name

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

    from src.importing.maxroll.models import AffixReference, GameAffix, GameAttribute, GameData, GameItem

LOGGER = logging.getLogger(__name__)
RARITY_BY_MAGIC_TYPE = {1: ItemRarity.Legendary, 2: ItemRarity.Unique, 3: ItemRarity.Set, 4: ItemRarity.Mythic}
UNIQUE_POWER_MAGIC_TYPES = {2, 4}
QUALIFIED_ITEM_TYPES = {
    "FocusBookOffHand": ItemType.Focus,
    "StaffDruid": ItemType.Staff,
    "StaffSorcerer": ItemType.Staff,
}
CHARM_SLOT_AFFIX_ID = 2609197
SKILL_RANK_FORMULAS = {"GearAffix_SkillRankBonus", "GearAffix_SkillRankBonus_1to2"}
SKILL_RANK_KEY_REGEX = re.compile(r"(?:_Category_|_Special_)(?P<label>[A-Za-z0-9]+)")
SKILL_RANK_DESCRIPTION_REGEX = re.compile(r"\{c_important\}([^{}]+)\{/c\}\s+Skills")
SKILL_DAMAGE_DESCRIPTION_REGEX = re.compile(r"\{c_important\}([^{}]+)\{/c\}\s*(.+)$")
SET_NAME_REGEX = re.compile(r"\{c_set\}([^{}]+)\{/c\}")
ATTRIBUTE_NAME_FORMULA_REGEX = re.compile(r"^(?:Affix|TemperedAffix_)(?:IgnoreModifiers|SkillRank|FlatResource)")
# Attributes that share the description of another attribute.
DESCRIPTION_ALIASES = {
    "On_Hit_Vulnerable_Proc_Chance": "On_Hit_Vulnerable_Proc",
    "Movement_Bonus_On_Elite_Kill": "Movement_Speed_Bonus_On_Elite_Kill",
}


def find_item_rarity(item: GameItem) -> ItemRarity:
    return RARITY_BY_MAGIC_TYPE.get(item.get("magicType", 0), ItemRarity.Common)


def find_item_type(type_name: str) -> ItemType | None:
    return QUALIFIED_ITEM_TYPES.get(type_name) or match_to_enum(ItemType, type_name, check_keys=True)


class AffixResolver:
    def __init__(self, data: GameData, class_name: str, *, import_greater_affixes: bool) -> None:
        self._data = data
        self._class_name = class_name
        self._import_greater_affixes = import_greater_affixes
        self._affixes = {affix["id"]: (key, affix) for key, affix in data["affixes"].items()}
        self._damage_types = data["uiStrings"].get("damageType", {})
        self._resource_types = data["uiStrings"].get("resourceType", {})
        self._skill_names = {skill["id"]: skill.get("name", "") for skill in data["skills"].values()}
        self._class_resource = next(
            (
                game_class["primaryResource"]["type"]
                for game_class in data["classes"].values()
                if game_class["name"].casefold() == class_name.casefold()
            ),
            None,
        )

    def legendary_aspect(self, reference: AffixReference) -> str | None:
        _, affix = self._affixes.get(reference["nid"], ("", {}))
        name = affix.get("prefix", affix.get("suffix"))
        return correct_name(name) if name is not None else None

    def resolve(self, references: Sequence[AffixReference], item_type: ItemType) -> list[Affix]:
        known_affixes = affix_dict_for_item_type(item_type)
        result = []
        for reference in references:
            if reference["nid"] not in self._affixes:
                continue
            key, affix = self._affixes[reference["nid"]]
            description = self._describe(key, affix, item_type)
            if description is None:
                continue
            description = re.sub(r"\[.*?\]|[^a-zA-Z ]", "", description).replace("SecondSeconds", "seconds")
            if not description:
                LOGGER.warning(
                    f"We were unable to map an attribute on item type {item_type.value} to an affix. Please report a bug and include a link to the build, we are skipping that affix."
                )
                continue
            name = closest_match(clean_str(description), known_affixes)
            if name is None:
                LOGGER.error(f"Couldn't match affix_id={reference}")
                continue
            is_greater = self._import_greater_affixes and reference.get("greater", False)
            result.append(Affix(name=name, type=AffixType.greater if is_greater else AffixType.normal))
        return result

    # None means the affix was skipped on purpose, an empty string that it could not be mapped.
    def _describe(self, key: str, affix: GameAffix, item_type: ItemType) -> str | None:
        if affix.get("magicType") in UNIQUE_POWER_MAGIC_TYPES:
            return None
        if affix["id"] == CHARM_SLOT_AFFIX_ID:
            return "charm slot"
        if not affix.get("attributes", []):
            return None
        attribute = self._select_attribute(affix)
        if attribute is None:
            LOGGER.warning(
                f"Unable to pick the resource of a multi-resource affix for class '{self._class_name}' on item type {item_type.value}, skipping affix and please report a bug."
            )
            return None
        name = self._attribute_name(attribute)
        if name == "Set_Item_Count":
            LOGGER.info("Skipping non-filterable MaxRoll set-count attribute '%s'", name)
            return None
        if attribute.get("formula", "").startswith("SancAffix_"):
            LOGGER.info(f"Skipping Transfiguration affix for item type '{item_type.value}'")
            return None
        if "param" in attribute:
            description = self._describe_parameter(key, affix, attribute, attribute["param"])
        else:
            description = self._data["attributeDescriptions"].get(DESCRIPTION_ALIASES.get(name, name).lower(), "")
            if not description:
                LOGGER.warning(
                    f"Unable to map {name} from MaxRoll data to an affix, skipping affix and please report a bug."
                )
                return None
        if "Talisman" in key and "Set" in key:
            if not (match := SET_NAME_REGEX.search(affix.get("desc", ""))):
                LOGGER.warning(
                    f"We thought affix {description} was a seal-based affix activated by a set but we could not determine the set. The affix is skipped, please report a bug with a link to the build."
                )
                return None
            return f"{match[1]} {description}"
        return description

    def _describe_parameter(self, key: str, affix: GameAffix, attribute: GameAttribute, param: int) -> str:
        match attribute.get("formula", ""):
            case "GearAffix_DamageType" | "GearAffix_DamageType_Greater":
                if str(param) in self._damage_types:
                    return f"{self._damage_types[str(param)]} Damage Multiplier"
                # Seal affixes encode the skill in the description.
                match = SKILL_DAMAGE_DESCRIPTION_REGEX.search(affix.get("desc", ""))
                return f"{match[1]} {match[2]}" if match else ""
            case "GearAffix_Resistance_Single":
                return f"{self._damage_types[str(param)]} Resistance"
            case "GearAffix_Resource_Per_Second":
                return f"{self._resource_types[str(param)]} Regeneration"
            case "GearAffix_Resource_On_Kill" | "GearAffix_Resource_On_Kill_Warlock":
                return f"{self._resource_types[str(param)]} On Kill"
            case _:
                return self._describe_general_parameter(key, attribute, param)

    def _describe_general_parameter(self, key: str, attribute: GameAttribute, param: int) -> str:
        formula = attribute.get("formula", "")
        if param in self._skill_names:
            return f"to {self._skill_names[param]}"
        if formula in SKILL_RANK_FORMULAS:
            label = self._skill_rank_label_from_descriptions(param) or _skill_rank_label(key)
            return f"to {label} skills" if label else ""
        if formula and not ATTRIBUTE_NAME_FORMULA_REGEX.match(formula):
            return ""
        name = self._attribute_name(attribute)
        if name == "Bucketed_Multiplicative_Damage_Type" and str(param) in self._damage_types:
            return f"{self._damage_types[str(param)]} Damage Multiplier"
        if name == "Resource_Regen_Per_Second" and str(param) in self._resource_types:
            return f"{self._resource_types[str(param)]} Regeneration"
        if name == "Skill_Rank_Skill_Tag_Bonus":
            labels = (_skill_rank_label(sibling_key) for sibling_key, _ in self._skill_rank_affixes(param))
            label = next(filter(None, labels), "")
            return f"to {label} skills" if label else ""
        return ""

    def _attribute_name(self, attribute: GameAttribute) -> str:
        game_attribute = self._data["attributes"].get(str(attribute["id"]))
        return game_attribute["name"] if game_attribute is not None else ""

    def _select_attribute(self, affix: GameAffix) -> GameAttribute | None:
        attributes = affix["attributes"]
        if len(attributes) == 1 or self._attribute_name(attributes[0]) != "Resource_Regen_Per_Second":
            return attributes[0]
        return next((attribute for attribute in attributes if attribute.get("param") == self._class_resource), None)

    def _skill_rank_affixes(self, param: int) -> Iterator[tuple[str, GameAffix]]:
        for key, affix in self._data["affixes"].items():
            if any(
                attribute.get("formula") in SKILL_RANK_FORMULAS and attribute.get("param") == param
                for attribute in affix.get("attributes", [])
            ):
                yield key, affix

    def _skill_rank_label_from_descriptions(self, param: int) -> str:
        descriptions = (affix.get("desc", "") for _, affix in self._skill_rank_affixes(param))
        matches = (SKILL_RANK_DESCRIPTION_REGEX.search(description) for description in descriptions)
        return next((match[1] for match in matches if match), "")


def _skill_rank_label(affix_key: str) -> str:
    if "SkillRankBonus_AllSkills" in affix_key:
        return "all"
    if not (match := SKILL_RANK_KEY_REGEX.search(affix_key)):
        return ""
    if match["label"] == "Bludgeoning":
        return "combat"
    label = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", match["label"])
    return re.sub(r"(?<=[A-Z])(?=[A-Z][a-z])", " ", label)
