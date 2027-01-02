from functools import partial
from typing import TYPE_CHECKING

from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QSpinBox, QWidget

from src.profiles.editor import refresh_widget_style
from src.profiles.validation import MAX_GREATER_AFFIX_COUNT

if TYPE_CHECKING:
    from src.profiles import CharmFilterModel, ItemFilterModel, SealFilterModel


def _count_text(count: int) -> str:
    if count == 0:
        return "(no greater affixes marked)"
    if count == 1:
        return "(1 greater affix marked)"
    return f"({count} greater affixes marked)"


class GreaterAffixControls(QWidget):
    def __init__(self, config: ItemFilterModel | CharmFilterModel | SealFilterModel, settings_key: str) -> None:
        super().__init__()
        self._config = config
        self._settings = QSettings("d4lf", "profile_editor")
        self._settings_key = settings_key

        self.min_greater = QSpinBox()
        self.min_greater.setRange(0, MAX_GREATER_AFFIX_COUNT)
        self.min_greater.setValue(config.min_greater_affix_count)
        self.min_greater.setMaximumWidth(80)
        self.min_greater.setToolTip(
            "Minimum number of checked affixes that must be Greater Affixes.\n"
            "0 = Accept items even without GAs (for leveling)\n"
            "1-4 = At least this many checked affixes must be GA"
        )
        self.min_greater.valueChanged.connect(partial(setattr, config, "min_greater_affix_count"))

        self.auto_sync_checkbox = QCheckBox("Auto Sync")
        self.auto_sync_checkbox.setToolTip(
            "When checked: Min Greater Affixes automatically matches the number of affixes marked as 'want greater'\n"
            "When unchecked: You can manually set Min Greater Affixes to any value"
        )
        self.auto_sync_checkbox.setChecked(self.auto_sync_enabled(self._settings, settings_key))
        self.auto_sync_checkbox.toggled.connect(self._toggle_auto_sync)

        self.count_label = QLabel(_count_text(self._count_greater()))
        self.count_label.setProperty("greaterCountLabel", True)  # ruff:ignore[FBT003]
        refresh_widget_style(self.count_label)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.min_greater)
        layout.addWidget(self.auto_sync_checkbox)
        layout.addWidget(self.count_label)
        layout.addStretch()
        self._apply_auto_sync_style()

    @staticmethod
    def auto_sync_enabled(settings: QSettings, settings_key: str) -> bool:
        return bool(settings.value(f"auto_sync_ga_{settings_key}", defaultValue=False, type=bool))

    def refresh(self) -> None:
        count = self._count_greater()
        self.count_label.setText(_count_text(count))
        if self.auto_sync_checkbox.isChecked():
            self.min_greater.setValue(count)

    def set_min_greater(self, value: int) -> None:
        if not self.auto_sync_checkbox.isChecked():
            self.min_greater.setValue(value)

    def _count_greater(self) -> int:
        return sum(affix.want_greater for pool in self._config.affix_pool for affix in pool.count)

    def _toggle_auto_sync(self, checked: bool) -> None:
        self._settings.setValue(f"auto_sync_ga_{self._settings_key}", checked)
        self._apply_auto_sync_style()
        self.refresh()

    def _apply_auto_sync_style(self) -> None:
        is_auto_sync = self.auto_sync_checkbox.isChecked()
        self.min_greater.setEnabled(not is_auto_sync)
        self.min_greater.setProperty("autoSyncSpin", is_auto_sync)
        refresh_widget_style(self.min_greater)
