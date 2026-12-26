from time import perf_counter_ns
from typing import override

from PyQt6 import sip
from PyQt6.QtWidgets import QApplication, QWidget

from src.profiles import DynamicItemFilterModel, ProfileDocumentStore
from src.profiles.affix import AffixesTab
from src.profiles.affix.group import AffixGroupEditor
from src.profiles.pool_controls import AffixWidget
from src.tools.benchmark import DATA

from .common import compare, report, save


class Eager(AffixesTab):
    @override
    def create_editor(self, model: DynamicItemFilterModel) -> QWidget:
        return AffixGroupEditor(model)


def run() -> None:
    app = QApplication([])
    base = ProfileDocumentStore(DATA, full_dump=False).load(DATA / "profile.yaml").profile.affixes[0]
    groups = [type(base)(root={f"Armor {i}": base.root["Armor"].model_copy(deep=True)}) for i in range(24)]

    def build(cls: type[AffixesTab]) -> AffixesTab:
        tabs = cls(groups.copy())
        tabs.load()
        return tabs

    pairs = []
    counts = [0, 0]
    for i in range(16):
        row = [0, 0]
        for j in (i % 2, 1 - i % 2):
            cls = (Eager, AffixesTab)[j]
            start = perf_counter_ns()
            widget = build(cls)
            app.processEvents()
            row[j] = (perf_counter_ns() - start) / 1e6
            counts[j] = len(widget.findChildren(QWidget))
            if widget.tab_names() != [f"Armor {x}" for x in range(24)]:
                raise ValueError
            for k in (0, 23, 1):
                widget.tab_widget.setCurrentIndex(k)
                page = widget.tab_widget.currentWidget()
                if not isinstance(page, AffixGroupEditor) or page.config != groups[k].root[f"Armor {k}"]:
                    raise ValueError
            sip.delete(widget)
        if i:
            pairs.append(row)
    report("affixes", pairs)
    report("child widgets", [counts])
    affixes = base.root["Armor"].affix_pool[0].count

    class Separate(AffixWidget):
        @override
        def populate_affix_combo(self) -> None:
            names = self.get_affix_dict()
            self.name_combo.addItems(sorted(names.values()))
            self.name_combo.setCurrentText(names[self.affix.name])

        @override
        def update_name(self, current_text: str | None = None) -> None:
            reverse = {v: k for k, v in self.get_affix_dict().items()}
            self.affix.name = reverse.get(current_text or self.name_combo.currentText(), "")

    def rows(cls: type[AffixWidget]) -> list[AffixWidget]:
        return [cls(a.model_copy(deep=True)) for _ in range(8) for a in affixes]

    original = rows(Separate)
    shared = rows(AffixWidget)

    def entries(widgets: list[AffixWidget]) -> int:
        return sum(m.rowCount() for m in {w.name_combo.model() for w in widgets} if m is not None)

    for a, b in zip(original, shared, strict=True):
        if a.name_combo.currentText() != b.name_combo.currentText() or a.name_combo.count() != b.name_combo.count():
            raise ValueError
    report("affix model rows", [[entries(original), entries(shared)]])
    label = original[0].name_combo.currentText()
    prefixes = [label[:i] for i in range(1, len(label) + 1)]

    def edit(w: AffixWidget) -> list[str]:
        values = []
        for prefix in prefixes:
            w.name_combo.setEditText(prefix)
            values.append(w.affix.name)
        return values

    compare("combo", lambda _: edit(original[0]), lambda _: edit(shared[0]))
    save("editor")


if __name__ == "__main__":
    run()
