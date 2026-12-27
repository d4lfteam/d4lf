import logging
from typing import override

from PyQt6.QtCore import QPoint, QSettings, QSize, Qt, QThreadPool, pyqtSignal
from PyQt6.QtGui import QCloseEvent, QIcon
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from src.desktop import ICON_PATH
from src.desktop.activity import QtLogHandler
from src.desktop.widgets import CheckmarkCheckBox
from src.importing.contracts import ImportOptions, ImportRequest, ImportSession, ImportSourceError, VariantMetadata
from src.importing.gui.constants import (
    GENERATE_DISABLED_FILENAME_PARTS_TOOLTIP,
    IMPORTER_WINDOW_LOGGERS,
    INSTRUCTIONS_TEXT,
)
from src.importing.gui.filename import FilenameControls
from src.importing.gui.support import LOGGER as SUPPORT_LOGGER
from src.importing.gui.support import fetch_variants_worker, import_worker
from src.importing.service import UnsupportedImportSourceError, open_session
from src.settings import get_settings

LOGGER = logging.getLogger(__name__)
THREADPOOL = QThreadPool()


def select_variants_dialog(parent: QWidget, variants: list[VariantMetadata], source_name: str) -> list[str] | None:
    dialog = QDialog(parent)
    dialog.setWindowTitle("Select variants to import")
    dialog.setMinimumWidth(300)
    layout = QVBoxLayout(dialog)
    layout.addWidget(
        QLabel(f"Found {len(variants)} variants in {source_name.title()}.\nSelect which variants to keep:")
    )
    checkboxes = [
        (variant.id, CheckmarkCheckBox(variant.name or f"Variant {i + 1}")) for i, variant in enumerate(variants)
    ]
    for _variant_id, cb in checkboxes:
        cb.setChecked(True)
        layout.addWidget(cb)
    button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    button_box.accepted.connect(dialog.accept)
    button_box.rejected.connect(dialog.reject)
    layout.addWidget(button_box)
    if dialog.exec() == QDialog.DialogCode.Accepted:
        return [variant_id for variant_id, cb in checkboxes if cb.isChecked()]
    return None


class ImporterWindow(QMainWindow):
    import_completed = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowIcon(QIcon(str(ICON_PATH)))
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.settings = QSettings("d4lf", "ImporterWindow")
        self.is_generating = False
        self._closing = False
        self._waiting_for_user_selection = False
        self._active_import_session: ImportSession | None = None
        self.setWindowTitle("Profile Importer - d2core / Maxroll / D4Builds / D4Guides / Mobalytics / InfinityBuilds")
        self.setMinimumSize(700, 600)
        self.resize(self.settings.value("size", QSize(700, 600)))
        self.move(self.settings.value("pos", QPoint(100, 100)))
        if self.settings.value("maximized", "false") == "true":
            self.showMaximized()
        self._build_ui()
        self.log_handler = QtLogHandler(self.log_output)
        for name in IMPORTER_WINDOW_LOGGERS:
            logger = logging.getLogger(name)
            logger.setLevel(logging.DEBUG)
            logger.addHandler(self.log_handler)

    def _build_ui(self) -> None:
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        layout = QVBoxLayout(main_widget)
        self._build_url_row(layout)
        self.filename_controls = FilenameControls(layout, self.settings, self._update_generate_button_state)
        self._update_generate_button_state()
        self._build_options(layout)
        layout.addWidget(QLabel("Log:"))
        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        layout.addWidget(self.log_output)
        layout.addWidget(QLabel("Instructions:"))
        instructions = QTextEdit()
        instructions.setText(INSTRUCTIONS_TEXT.format(user_dir=get_settings().user_dir))
        instructions.setReadOnly(True)
        instructions.setMaximumHeight(200)
        instructions.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        layout.addWidget(instructions)

    def _build_url_row(self, layout: QVBoxLayout) -> None:
        row = QHBoxLayout()
        row.addWidget(QLabel("URL:"))
        self.input_box = QLineEdit()
        self.input_box.textChanged.connect(self._update_generate_button_state)
        row.addWidget(self.input_box)
        self.generate_button = QPushButton("Generate")
        self.generate_button.setEnabled(False)
        self.generate_button.clicked.connect(self._generate_button_click)
        row.addWidget(self.generate_button)
        layout.addLayout(row)

    def _build_options(self, layout: QVBoxLayout) -> None:
        grid = QGridLayout()
        grid.setContentsMargins(0, 10, 0, 10)
        grid.setSpacing(10)
        layout.addLayout(grid)

        def option(name: str, key: str, tooltip: str, *, default: bool = False) -> CheckmarkCheckBox:
            box = CheckmarkCheckBox(name)
            box.setChecked(str(self.settings.value(key, default)).casefold() == "true")
            box.setToolTip(tooltip)
            box.toggled.connect(lambda checked: self.settings.setValue(key, checked))
            grid.addWidget(box, *divmod(grid.count(), 3))
            return box

        self.import_aspect_upgrades_checkbox = option(
            "Import Aspect Upgrades",
            "import_aspect_upgrades",
            "Include legendary aspect upgrades from the build.",
            default=True,
        )
        self.import_charms_checkbox = option(
            "Import Charms",
            "import_charms",
            "Include charms. D4Guides requires Google Chrome for this option.",
            default=True,
        )
        self.import_seals_checkbox = option(
            "Import Seals",
            "import_seals",
            "Include seals. D4Guides requires Google Chrome for this option.",
            default=True,
        )
        self.import_gas_checkbox = option(
            "Include GAs", "import_greater_affixes", "Import greater affix tags from the build."
        )
        self.require_all_gas_checkbox = option(
            "Require all GAs", "require_all_greater_affixes", "Require all tagged greater affixes to match."
        )
        self.export_paragon_checkbox = option(
            "Import Paragon", "export_paragon", "Import boards for the Paragon overlay."
        )
        self.add_to_profiles_checkbox = option("Add to profiles", "add_to_profiles", "Activate the generated profile.")
        self.multi_build_checkbox = option(
            "Multi Build Import", "multi_build_import", "Import multiple builds from the link."
        )
        self._update_greater_affix_dependency()
        self.import_gas_checkbox.stateChanged.connect(self._update_greater_affix_dependency)

    def _update_greater_affix_dependency(self) -> None:
        enabled = self.import_gas_checkbox.isChecked()
        self.require_all_gas_checkbox.setEnabled(enabled)
        if not enabled:
            self.require_all_gas_checkbox.setChecked(False)

    def _update_generate_button_state(self) -> None:
        if self.is_generating:
            self.generate_button.setEnabled(False)
            return
        url_ready = bool(self.input_box.text().strip())
        filename_ready = bool(self.filename_controls.input_box.text().strip()) or bool(
            self.filename_controls.selected_parts()
        )
        self.generate_button.setEnabled(url_ready and filename_ready)
        if url_ready and not filename_ready:
            self.generate_button.setToolTip(GENERATE_DISABLED_FILENAME_PARTS_TOOLTIP)
        elif not url_ready:
            self.generate_button.setToolTip("Enter a URL to generate a profile.")
        else:
            self.generate_button.setToolTip("")

    def _generate_button_click(self) -> None:
        self.log_output.clear()
        request = ImportRequest(
            url=self.input_box.text(),
            options=ImportOptions(
                import_aspect_upgrades=self.import_aspect_upgrades_checkbox.isChecked(),
                import_charms=self.import_charms_checkbox.isChecked(),
                import_seals=self.import_seals_checkbox.isChecked(),
                add_to_profiles=self.add_to_profiles_checkbox.isChecked(),
                import_greater_affixes=self.import_gas_checkbox.isChecked(),
                require_greater_affixes=self.require_all_gas_checkbox.isChecked(),
                export_paragon=self.export_paragon_checkbox.isChecked(),
                multi_build=self.multi_build_checkbox.isChecked(),
                custom_file_name=self.filename_controls.input_box.text(),
                filename_parts=self.filename_controls.selected_parts(),
            ),
        )
        self._current_request = request
        if (session := self._open_import_session(request.url, request.options.multi_build)) is None:
            return
        self._active_import_session = session
        if request.options.multi_build:
            worker = fetch_variants_worker(request, self._on_worker_finished, self._active_import_session)
            worker.signals.variants_extracted.connect(self._on_variants_extracted)
        else:
            worker = import_worker(request, self._on_worker_finished, self._active_import_session)
        self.is_generating = True
        self.generate_button.setEnabled(False)
        self.generate_button.setText("Generating...")
        THREADPOOL.start(worker)

    def _open_import_session(self, url: str, multi_build: bool) -> ImportSession | None:
        try:
            return open_session(url)
        except ImportSourceError as error:
            SUPPORT_LOGGER.error("%s", error)
        except UnsupportedImportSourceError:
            kind = "Fetch variants" if multi_build else "Import"
            SUPPORT_LOGGER.exception("%s worker failed", kind)
        self._on_worker_finished()
        return None

    def _on_worker_finished(self) -> None:
        if self._closing or self._waiting_for_user_selection:
            return
        self._release_import_session()
        self.is_generating = False
        self.generate_button.setText("Generate")
        self.filename_controls.input_box.clear()
        self._update_generate_button_state()
        self.import_completed.emit()

    def _on_variants_extracted(self, variants: list[VariantMetadata]) -> None:
        if self._closing or self._active_import_session is None:
            return
        self._waiting_for_user_selection = True
        selected_ids = select_variants_dialog(self, variants, "the build guide")
        if selected_ids is None or not selected_ids:
            LOGGER.info("No variants selected or dialog cancelled, aborting import.")
            self._on_persist_finished()
            return
        LOGGER.info(f"User selected {len(selected_ids)} variant(s). Generating...")
        self.generate_button.setText("Saving...")
        request = self._current_request.with_variant_selection(tuple(selected_ids))
        worker = import_worker(request, self._on_persist_finished, self._active_import_session)
        THREADPOOL.start(worker)

    def _on_persist_finished(self) -> None:
        if self._closing:
            return
        self._waiting_for_user_selection = False
        self._on_worker_finished()

    def _release_import_session(self) -> None:
        session, self._active_import_session = self._active_import_session, None
        if session is not None:
            session.close()

    @override
    def closeEvent(self, a0: QCloseEvent | None) -> None:
        self._closing = True
        if not self.isMaximized():
            self.settings.setValue("size", self.size())
            self.settings.setValue("pos", self.pos())
        self.settings.setValue("maximized", "true" if self.isMaximized() else "false")
        for name in IMPORTER_WINDOW_LOGGERS:
            logging.getLogger(name).removeHandler(self.log_handler)
        self._release_import_session()
        if a0 is not None:
            a0.accept()
