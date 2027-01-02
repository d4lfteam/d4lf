import logging
import time
from functools import partial

import src.perception
from src.automation import CharInventory, Stash, click_pointer
from src.game_data import ItemRarity, ItemType, is_sigil
from src.item import ASPECT_UPGRADES_LABEL, AffixType
from src.item.filter import Filter
from src.loot.colors import drop_item_from_inventory, is_ignored_item, mark_as_favorite, mark_as_junk, reset_item_status
from src.perception import capture, save_diagnostic
from src.settings import ItemRefreshType, UnfilteredUniquesType, get_settings

LOGGER = logging.getLogger(__name__)
MIN_AFFIXED_ITEMS_FOR_SANITY_CHECK = 2
ALL_GREATER_AFFIX_SUSPICIOUS_RATIO = 0.8


def check_items(
    inv: CharInventory | Stash,
    force_refresh: ItemRefreshType,
    stash_is_open: bool = False,
    no_match_action: str = "junk",
) -> None:
    occupied, _ = inv.get_item_slots()

    if force_refresh in {ItemRefreshType.force_with_filter, ItemRefreshType.force_without_filter}:
        reset_item_status(occupied, inv)
        occupied, _ = inv.get_item_slots()

    if force_refresh == ItemRefreshType.force_without_filter:
        return

    num_fav = sum(1 for slot in occupied if slot.is_fav)
    num_junk = sum(1 for slot in occupied if slot.is_junk)
    LOGGER.info(f"Items: {len(occupied)} (favorite: {num_fav}, junk: {num_junk}) in {inv.menu_name}")
    num_of_items_with_all_ga = 0
    num_of_affixed_items_checked = 0
    start_checking_items = time.time()
    evaluator = Filter().for_scan()
    for item in occupied:
        if item.is_junk or item.is_fav:
            continue
        guard = partial(inv.require_slot, item)
        try:
            item_descr = inv.read_slot(item)
        except InterruptedError:
            raise
        except Exception:
            save_diagnostic("tts_error", img=capture())
            LOGGER.exception(f"Error in TTS read_descr. {src.perception.latest_item_lines()=}")
            continue
        LOGGER.debug(f"Parsed item based on TTS: {item_descr}")
        if item_descr is None:
            continue

        if is_ignored_item(item_descr):
            if (
                not stash_is_open
                and item_descr.item_type == ItemType.TemperManual
                and get_settings().general.auto_use_temper_manuals
            ):
                guard()
                click_pointer("right")
            continue

        num_of_affixed_items_checked += 1
        if item_descr.affixes and all(affix.type == AffixType.greater for affix in item_descr.affixes):
            num_of_items_with_all_ga += 1

        res = evaluator.should_keep(item_descr)
        guard()
        if res.skipped:
            continue

        handle_no_match = (
            drop_item_from_inventory
            if no_match_action == "drop"
            else partial(mark_as_junk, name=item_descr.original_name)
        )
        matched_any_affixes = len(res.matched) > 0 and len(res.matched[0].matched_affixes) > 0
        matched_profile_legendary_aspect = any(
            match.profile.endswith(f".{ASPECT_UPGRADES_LABEL}") for match in res.matched
        )

        if item_descr.rarity == ItemRarity.Unique and item_descr.item_type != ItemType.Tribute:
            if not res.keep:
                handle_no_match(guard)
            elif len(res.matched) == 1 and res.matched[0].profile.lower() == "cosmetics":
                LOGGER.info("Ignoring unique because it matches no filters and is a cosmetic upgrade.")
            elif any(match.aspect_match for match in res.matched) and get_settings().general.mark_as_favorite:
                # A matched unique aspect can override the default handling of unfiltered uniques.
                mark_as_favorite(guard, item_descr.original_name)
            elif get_settings().general.handle_uniques == UnfilteredUniquesType.favorite:
                mark_as_favorite(guard, item_descr.original_name)
        elif not res.keep:
            if get_settings().general.do_not_junk_ancestral_legendaries and item_descr.is_ancestral:
                LOGGER.info("Skipping marking as junk because it is an ancestral legendary.")
            else:
                handle_no_match(guard)
        elif (
            matched_any_affixes
            or matched_profile_legendary_aspect
            or item_descr.rarity == ItemRarity.Mythic
            or is_sigil(item_descr.item_type)
            or item_descr.item_type == ItemType.Tribute
        ) and get_settings().general.mark_as_favorite:
            mark_as_favorite(guard, item_descr.original_name)

    LOGGER.debug(f"Time to filter all items in stash/inventory tab: {time.time() - start_checking_items:.2f}s")

    if num_of_affixed_items_checked > MIN_AFFIXED_ITEMS_FOR_SANITY_CHECK and (
        num_of_items_with_all_ga / num_of_affixed_items_checked > ALL_GREATER_AFFIX_SUSPICIOUS_RATIO
    ):
        LOGGER.warning(
            f"{num_of_items_with_all_ga} out of {num_of_affixed_items_checked} non-junk rarity items checked had all greater affixes. You are either exceptionally lucky or have not enabled Advanced Tooltip Information in Options > Gameplay"
        )


def run_loot_filter(force_refresh: ItemRefreshType = ItemRefreshType.no_refresh, no_match_action: str = "junk") -> None:
    LOGGER.info("Running loot filter")
    try:
        _filter_open_containers(force_refresh, no_match_action)
    except InterruptedError:
        LOGGER.warning(
            "Stopped the loot filter because the game lost focus or the item under the pointer could not be confirmed"
        )


def _filter_open_containers(force_refresh: ItemRefreshType, no_match_action: str) -> None:
    inv = CharInventory()
    stash = Stash()
    inv.park_pointer()

    if stash.is_open():
        for tab in get_settings().general.check_chest_tabs:
            if not stash.switch_to_tab(tab):
                LOGGER.warning("Stopped before stash tab %s because the active tab could not be confirmed", tab + 1)
                return
            time.sleep(0.3)
            check_items(stash, force_refresh, stash_is_open=True)
            # The tooltip of the last item can cover the stash tabs.
            inv.park_pointer()
            time.sleep(0.3)
        check_items(inv, force_refresh, stash_is_open=True)
    else:
        if not inv.open():
            save_diagnostic("inventory_not_open", img=capture())
            LOGGER.error("Inventory did not open up")
            return
        check_items(inv, force_refresh, no_match_action=no_match_action)
    inv.park_pointer()
    LOGGER.info("Loot filter done")
