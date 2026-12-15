#!/usr/bin/env python3
"""BA2 Manager — PyQt6 GUI for Starfield/Constellation BA2 archives."""

import json
import locale
import os
import shutil
import subprocess
import struct
import sys
import tempfile
from pathlib import Path

from PyQt6.QtCore import Qt, QThread, QObject, pyqtSignal, QDir, QUrl, QTimer
from PyQt6.QtGui import (
    QAction, QDesktopServices, QDragEnterEvent, QDropEvent, QFileSystemModel, QIcon, QImage, QPixmap,
)
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QMenu, QTreeView, QTreeWidget, QTreeWidgetItem, QPushButton,
    QLabel, QLineEdit, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QCheckBox, QProgressBar,
    QFileDialog, QMessageBox, QSplitter, QGroupBox, QToolBar,
    QAbstractItemView, QHeaderView, QInputDialog, QPlainTextEdit, QScrollArea, QSizePolicy,
)
import ispc_texcomp
import texture2ddecoder

import ba2_core
import ba2_audio
import ba2_lang

CONFIG_FILE = Path(os.environ.get(
    "BA2_GUI_CONFIG_FILE", Path(__file__).parent / "ba2_gui.cfg"
))


def load_config() -> dict:
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def save_config(cfg: dict):
    try:
        CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
    except Exception:
        pass


class TaskWorker(QObject):
    progress = pyqtSignal(int, int)
    finished = pyqtSignal(bool, str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            msg = self.fn(self._cb)
            self.finished.emit(True, msg)
        except Exception as e:
            self.finished.emit(False, str(e))

    def _cb(self, current: int, total: int):
        self.progress.emit(current, total)


class ScaledImageLabel(QLabel):
    """QLabel, ktorý automaticky prispôsobuje obrázok svojej veľkosti (pre náhľad DDS)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pixmap: QPixmap | None = None
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(80, 80)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)

    def set_image(self, image: QImage | None, text: str = ""):
        self._pixmap = QPixmap.fromImage(image) if image is not None else None
        if self._pixmap is None:
            self.setPixmap(QPixmap())
            self.setText(text)
        else:
            self.setText("")
            self._rescale()

    def _rescale(self):
        if self._pixmap is not None:
            self.setPixmap(self._pixmap.scaled(
                self.size(), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._rescale()


class ArchiveTree(QTreeWidget):
    """Strom obsahu archívu, ktorý prijíma súbory pretiahnuté z prehliadača súborov."""
    filesDropped = pyqtSignal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DropOnly)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
            event.acceptProposedAction()
            if paths:
                self.filesDropped.emit(paths)
        else:
            super().dropEvent(event)


DDS_INLINE_LIMIT = 64 * 1024 * 1024   # väčšie DDS sa v rýchlom náhľade nenačítavajú


def _load_app_icon() -> QIcon:
    base_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    for name in ("app_icon.ico", "app_icon.png"):
        p = base_dir / name
        if p.exists():
            return QIcon(str(p))
    return QIcon()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.cfg = load_config()
        lang_code = self.cfg.get("language")
        if not lang_code:
            sys_loc = locale.getlocale()[0] or os.environ.get("LANG", "en")
            lang_code = ba2_lang.from_locale(sys_loc)
        self.lang_code = lang_code
        self.tr_dict = ba2_lang.get(self.lang_code)

        self.current_archive: ba2_core.BA2Archive | None = None
        self.audio_player = ba2_audio.Player()
        self.audio_tmp_dir = tempfile.mkdtemp(prefix="ba2_audio_")
        self._thread: QThread | None = None
        self._worker: TaskWorker | None = None
        self._clipboard_path: str | None = None
        self._clipboard_cut: bool = False
        self._reload_after: str | None = None
        self._archive_dds_shown: bool = False

        self.setAcceptDrops(True)
        self._init_ui()
        self._apply_translations()
        self._update_recent_files_menu()

    def t(self, key: str, fallback: str = "") -> str:
        return self.tr_dict.get(key, fallback or key)

    def closeEvent(self, event):
        self.audio_player.stop()
        shutil.rmtree(self.audio_tmp_dir, ignore_errors=True)
        self._save_config()
        super().closeEvent(event)

    def _init_ui(self):
        self.setMinimumSize(950, 680)
        self.resize(1150, 780)

        menubar = self.menuBar()

        self.file_menu = menubar.addMenu("&File")
        self.act_open_archive = QAction(self, triggered=self.open_archive)
        self._recent_files_menu = QMenu("Recent", self.file_menu)
        self.act_exit = QAction("Exit", self, triggered=self.close)
        self.file_menu.addAction(self.act_open_archive)
        self.file_menu.addMenu(self._recent_files_menu)
        self.file_menu.addSeparator()
        self.file_menu.addAction(self.act_exit)

        self.extract_menu = menubar.addMenu("&Extract")
        self.act_extract_all = QAction(self, triggered=self.extract_all)
        self.act_extract_selected = QAction(self, triggered=self.extract_selected)
        self.extract_menu.addAction(self.act_extract_all)
        self.extract_menu.addAction(self.act_extract_selected)

        self.repack_menu = menubar.addMenu("&Repack")
        self.act_repack = QAction(self, triggered=self.repack_archive)
        self.repack_menu.addAction(self.act_repack)

        self.create_menu = menubar.addMenu("&Create")
        self.act_create_gnrl = QAction(self, triggered=lambda: self.create_archive(False))
        self.act_create_dx10 = QAction(self, triggered=lambda: self.create_archive(True))
        self.create_menu.addAction(self.act_create_gnrl)
        self.create_menu.addAction(self.act_create_dx10)

        self.zip_menu = menubar.addMenu("&ZIP")
        self.act_zip_selected = QAction(self, triggered=self.zip_selected)
        self.zip_menu.addAction(self.act_zip_selected)

        self.tools_menu = menubar.addMenu("&Tools")
        self.act_play_audio = QAction("▶️ Play Audio", self, triggered=self.play_audio)
        self.act_stop_audio = QAction("⏹️ Stop Audio", self, triggered=self.stop_audio)
        self.tools_menu.addAction(self.act_play_audio)
        self.tools_menu.addAction(self.act_stop_audio)

        self.settings_menu = menubar.addMenu("&Settings")
        self.act_compress = QAction(self, checkable=True, triggered=self._save_config)
        self.act_compress.setChecked(bool(self.cfg.get("compress", False)))
        self.act_use_root = QAction(self, checkable=True, triggered=self._save_config)
        self.act_use_root.setChecked(bool(self.cfg.get("use_root", True)))
        self.settings_menu.addAction(self.act_use_root)

        self.lang_menu = menubar.addMenu("&Language")
        self._build_language_menu(self.lang_menu)

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(8, 8, 8, 8)
        main_layout.setSpacing(6)

        toolbar = QToolBar("Quick Actions", self)
        toolbar.setMovable(False)
        self.addToolBar(toolbar)

        self.btn_open = QPushButton()
        self.btn_open.clicked.connect(self.open_archive)
        self.btn_extract_all = QPushButton()
        self.btn_extract_all.clicked.connect(self.extract_all)
        self.btn_extract_sel = QPushButton()
        self.btn_extract_sel.clicked.connect(self.extract_selected)
        self.btn_repack = QPushButton()
        self.btn_repack.clicked.connect(self.repack_archive)
        self.btn_create_gnrl = QPushButton()
        self.btn_create_gnrl.clicked.connect(lambda: self.create_archive(False))
        self.btn_create_dx10 = QPushButton()
        self.btn_create_dx10.clicked.connect(lambda: self.create_archive(True))
        self.btn_zip = QPushButton("🗜️ ZIP")
        self.btn_zip.clicked.connect(self.zip_selected)
        self.btn_play = QPushButton("▶️ Play")
        self.btn_play.clicked.connect(self.play_audio)
        self.btn_stop = QPushButton("⏹️ Stop")
        self.btn_stop.clicked.connect(self.stop_audio)

        for b in (
            self.btn_open, self.btn_extract_all, self.btn_extract_sel,
            self.btn_repack, self.btn_create_gnrl, self.btn_create_dx10,
            self.btn_zip, self.btn_play, self.btn_stop,
        ):
            toolbar.addWidget(b)
        self.comp_level_combo = QComboBox()
        self.comp_level_combo.addItems(["0: No compression", "1: Fast (lvl 1)", "3: Low (lvl 3)", "6: Standard / CK (lvl 6)", "9: High (lvl 9)"])
        self.comp_level_combo.setCurrentIndex({0: 0, 1: 1, 3: 2, 6: 3, 9: 4}.get(int(self.cfg["comp_level"][0] if isinstance(self.cfg.get("comp_level"), list) else self.cfg.get("comp_level", 6)), 3))
        # The selected level is the source of truth for whether compression is enabled.
        self.act_compress.setChecked(self.comp_level_combo.currentIndex() > 0)
        self.comp_level_combo.currentIndexChanged.connect(self._on_comp_level_changed)
        self.dx10_ver_combo = QComboBox()
        self.dx10_ver_combo.addItems(["Textures: DX10 v2 (zlib)", "Textures: DX10 v3 (LZ4)"])
        self.dx10_ver_combo.setEnabled(self.comp_level_combo.currentIndex() > 0)
        self.dx10_ver_combo.setCurrentIndex(1 if self.cfg.get("dx10_v3", False) else 0)
        self.dx10_ver_combo.currentIndexChanged.connect(self._save_config)
        

        search_layout = QHBoxLayout()
        self.lbl_search = QLabel()
        search_layout.addWidget(self.lbl_search)
        self.search_input = QLineEdit()
        self.search_input.textChanged.connect(self.filter_tree)
        search_layout.addWidget(self.search_input, 2)

        search_layout.addWidget(QLabel("Mode:"))
        self.search_mode_combo = QComboBox()
        self.search_mode_combo.addItems(["Text", "Wildcard", "Regex"])
        self.search_mode_combo.setCurrentText(self.cfg.get("search_mode", "Text"))
        self.search_mode_combo.currentTextChanged.connect(lambda: self.filter_tree(self.search_input.text()))
        search_layout.addWidget(self.search_mode_combo)
        self.lbl_comp = QLabel(" Compression: ")
        search_layout.addWidget(self.lbl_comp)
        search_layout.addWidget(self.comp_level_combo)
        search_layout.addWidget(self.dx10_ver_combo)



        self.also_zip_cb = QCheckBox("Also ZIP")
        self.also_zip_cb.setChecked(bool(self.cfg.get("also_zip", False)))
        self.also_zip_cb.stateChanged.connect(self._save_config)
        search_layout.addWidget(self.also_zip_cb)

        main_layout.addLayout(search_layout)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        self.fs_group = QGroupBox(self.t("file_browser"))
        fs_layout = QVBoxLayout(self.fs_group)
        self.fs_model = QFileSystemModel()
        start_dir = self.cfg.get("dir_open") or self.cfg.get("last_archive") or str(Path.home())
        source_root = "" if os.name == "nt" else QDir.rootPath()
        self.fs_model.setRootPath(source_root)
        self.fs_model.setFilter(
            QDir.Filter.AllDirs | QDir.Filter.Files | QDir.Filter.NoDotAndDotDot
            | QDir.Filter.Hidden | QDir.Filter.System
        )

        self.fs_tree = QTreeView()
        self.fs_tree.setModel(self.fs_model)
        self.fs_tree.setRootIndex(self.fs_model.index(source_root))
        self.fs_tree.setRootIsDecorated(True)
        self.fs_tree.setItemsExpandable(True)
        self._expand_fs_path(start_dir)
        self.fs_tree.setHeaderHidden(True)
        for col in range(1, self.fs_model.columnCount()):
            self.fs_tree.hideColumn(col)
        self.fs_tree.doubleClicked.connect(self._on_fs_double_clicked)
        self.fs_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.fs_tree.customContextMenuRequested.connect(self._on_fs_context_menu)
        self.fs_tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.fs_tree.setDragEnabled(True)
        self.fs_tree.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.fs_tree.selectionModel().currentChanged.connect(self._on_fs_current_changed)

        self.preview_box = QWidget()
        pv_layout = QVBoxLayout(self.preview_box)
        pv_layout.setContentsMargins(0, 0, 0, 0)
        pv_layout.setSpacing(2)
        self.preview_image = ScaledImageLabel()
        self.preview_info = QLabel()
        self.preview_info.setWordWrap(True)
        self.preview_info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        pv_layout.addWidget(self.preview_image, 1)
        pv_layout.addWidget(self.preview_info)
        self.preview_box.hide()

        fs_splitter = QSplitter(Qt.Orientation.Vertical)
        fs_splitter.addWidget(self.fs_tree)
        fs_splitter.addWidget(self.preview_box)
        fs_splitter.setStretchFactor(0, 3)
        fs_splitter.setStretchFactor(1, 2)
        fs_layout.addWidget(fs_splitter, 1)

        quick_group = QGroupBox("Quick Access")
        quick_lay = QVBoxLayout(quick_group)
        quick_lay.setContentsMargins(6, 4, 6, 4)
        quick_lay.setSpacing(3)
        for label, sub in (("🖥️ Desktop", "Desktop"), ("📄 Documents", "Documents"), ("📥 Downloads", "Downloads"), ("🏠 Home", "")):
            btn_q = QPushButton(label)
            btn_q.setStyleSheet("text-align: left; padding: 3px 8px;")
            btn_q.setToolTip(str(Path.home() / sub if sub else Path.home()))
            btn_q.clicked.connect(lambda _c, s=sub: self._jump_to_user_folder(s))
            quick_lay.addWidget(btn_q)
        fs_layout.addWidget(quick_group)
        splitter.addWidget(self.fs_group)

        self.archive_group = QGroupBox(self.t("archive_contents"))
        archive_layout = QVBoxLayout(self.archive_group)
        self.archive_tree = ArchiveTree()
        self.archive_tree.filesDropped.connect(self._on_files_dropped_to_archive)
        self.archive_tree.currentItemChanged.connect(self._on_archive_current_changed)
        self.archive_tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.archive_tree.setAlternatingRowColors(True)
        self.archive_tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.archive_tree.itemDoubleClicked.connect(self._on_archive_double_clicked)
        archive_layout.addWidget(self.archive_tree)
        splitter.addWidget(self.archive_group)

        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 3)
        main_layout.addWidget(splitter, 1)

        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        main_layout.addWidget(self.progress_bar)

        self.status_label = QLabel()
        self.statusBar().addWidget(self.status_label, 1)

    # ── Languages ─────────────────────────────────────────────

    def _build_language_menu(self, menu: QMenu):
        menu.clear()
        for code, name in ba2_lang.NAMES.items():
            act = QAction(name, self, checkable=True)
            act.setChecked(code == self.lang_code)
            act.triggered.connect(lambda checked, c=code: self._switch_language(c))
            menu.addAction(act)

    def _switch_language(self, code: str):
        self.lang_code = code
        self.tr_dict = ba2_lang.get(code)
        self.cfg["language"] = code
        save_config(self.cfg)
        self._build_language_menu(self.lang_menu)
        self._apply_translations()

    def _apply_translations(self):
        self.fs_group.setTitle(self.t("file_browser"))
        self.archive_group.setTitle(self.t("archive_contents"))
        if self.current_archive:
            arc = self.current_archive
            self.setWindowTitle(f"{self.t('title')} — {Path(arc.path).name} [{arc.type} v{arc.version}]")
            self.status_label.setText(self.t("loaded").format(len(arc.entries), arc.version, arc.type))
        else:
            self.setWindowTitle(self.t("title"))
            self.status_label.setText(self.t("no_file"))

        self.act_open_archive.setText(self.t("open"))
        self.act_extract_all.setText(self.t("export_all"))
        self.act_extract_selected.setText(self.t("export_sel"))
        self.act_repack.setText(self.t("repack_sel"))
        self.act_create_gnrl.setText(f"{self.t('pack')} (GNRL)")
        self.act_create_dx10.setText(f"{self.t('pack')} (DX10)")
        self.act_zip_selected.setText("ZIP")
        self.act_compress.setText(self.t("compress"))
        self.act_use_root.setText(self.t("use_root"))
        self.lang_menu.setTitle(self.t("language").rstrip(":"))

        self.btn_open.setText(self.t("open"))
        self.btn_extract_all.setText(self.t("export_all"))
        self.btn_extract_sel.setText(self.t("export_sel"))
        self.btn_repack.setText(self.t("repack_sel"))
        self.btn_create_gnrl.setText(f"{self.t('pack')} (GNRL)")
        self.btn_create_dx10.setText(f"{self.t('pack')} (DX10)")

        self.file_menu.setTitle(self.t("open").replace("📂 ", "").split()[0])
        self._recent_files_menu.setTitle(self.t("recent"))
        self.extract_menu.setTitle(self.t("export_all").split()[0])
        self.repack_menu.setTitle(self.t("repack_all").split()[0])
        self.create_menu.setTitle(self.t("pack").replace("📦 ", "").split()[0])
        self.tools_menu.setTitle("Audio")
        self.settings_menu.setTitle(self.t("compress").split()[0])

        self.btn_zip.setText("🗜️ " + self.t("export_zip"))
        self.btn_play.setText(self.t("play"))
        self.btn_stop.setText(self.t("stop"))
        self.act_play_audio.setText(self.t("play"))
        self.act_stop_audio.setText(self.t("stop"))
        self.act_zip_selected.setText(self.t("export_zip"))
        self.also_zip_cb.setText(self.t("also_zip"))

        self.lbl_search.setText(self.t("search"))
        self.lbl_comp.setText(" " + self.t("comp_lbl") + " ")
        for i, k in enumerate(("comp_0", "comp_1", "comp_3", "comp_6", "comp_9")):
            self.comp_level_combo.setItemText(i, self.t(k))
        self.archive_tree.setHeaderLabels([
            self.t("col_path"), "Type", self.t("col_size"), self.t("col_packed")
        ])

    def _selected_comp_params(self):
        lvl = [0, 1, 3, 6, 9][self.comp_level_combo.currentIndex()]
        return (False, 6) if (not self.act_compress.isChecked() or lvl == 0) else (True, lvl)

    def _on_comp_level_changed(self):
        lvl = [0, 1, 3, 6, 9][self.comp_level_combo.currentIndex()]
        self.act_compress.blockSignals(True); self.act_compress.setChecked(lvl > 0); self.act_compress.blockSignals(False)
        self.dx10_ver_combo.setEnabled(lvl > 0)
        self._save_config()

    def _save_config(self):
        lvl = [0, 1, 3, 6, 9][self.comp_level_combo.currentIndex()] if self.act_compress.isChecked() else 0
        self.cfg["compress"] = self.act_compress.isChecked()
        self.cfg["comp_level"] = lvl
        self.cfg["dx10_v3"] = (self.dx10_ver_combo.currentIndex() == 1)
        self.cfg["use_root"] = self.act_use_root.isChecked()
        self.cfg["search_mode"] = self.search_mode_combo.currentText()
        self.cfg["also_zip"] = self.also_zip_cb.isChecked()
        save_config(self.cfg)

    def _jump_to_user_folder(self, subfolder: str):
        base = Path.home() / subfolder if subfolder else Path.home()
        if not base.exists():
            base = Path.home()
        self._expand_fs_path(str(base))
        idx = self.fs_model.index(str(base))
        if idx.isValid():
            self.fs_tree.setCurrentIndex(idx)

    def _jump_to_user_folder(self, subfolder: str):
        base = Path.home() / subfolder if subfolder else Path.home()
        if not base.exists():
            base = Path.home()
        self._expand_fs_path(str(base))
        idx = self.fs_model.index(str(base))
        if idx.isValid():
            self.fs_tree.setCurrentIndex(idx)

    def _expand_fs_path(self, path: str):
        target = Path(path).expanduser()
        if not target.is_dir():
            target = target.parent

        for directory in reversed((target, *target.parents)):
            index = self.fs_model.index(str(directory))
            if index.isValid():
                self.fs_tree.expand(index)

        target_index = self.fs_model.index(str(target))
        if target_index.isValid():
            self.fs_tree.scrollTo(target_index)

    # ── File Browser Context Menu ─────────────────────────────

    def _on_fs_context_menu(self, pos):
        index = self.fs_tree.indexAt(pos)
        if index.isValid():
            target_path = self.fs_model.filePath(index)
            base_dir = target_path if os.path.isdir(target_path) else os.path.dirname(target_path)
        else:
            target_path = self.fs_model.rootPath()
            base_dir = target_path

        menu = QMenu(self)
        act_new_dir = menu.addAction("📁 Nový priečinok / New Folder…")
        act_rename = menu.addAction("✏️ Premenovať / Rename…") if index.isValid() else None
        menu.addSeparator()
        act_cut = menu.addAction(self.t("ctx_cut", "✂️ Cut")) if index.isValid() else None
        act_copy = menu.addAction(self.t("ctx_copy", "📋 Copy")) if index.isValid() else None
        act_paste = menu.addAction(self.t("ctx_paste", "📥 Paste")) if self._clipboard_path else None
        menu.addSeparator()
        act_add_ba2 = None
        act_new_gnrl = None
        act_new_dx10 = None
        if index.isValid():
            act_add_ba2 = menu.addAction("➕ Pridať do otvoreného BA2 / Add to open BA2…")
            act_add_ba2.setEnabled(self.current_archive is not None)
            act_new_gnrl = menu.addAction(self.t("ctx_new_gnrl", "📦 Create BA2 (GNRL)..."))
            act_new_dx10 = menu.addAction(self.t("ctx_new_dx10", "🖼️ Create BA2 (DX10)..."))
            menu.addSeparator()
        act_open_fm = menu.addAction("🗂️ Otvoriť v správcovi súborov")

        chosen = menu.exec(self.fs_tree.viewport().mapToGlobal(pos))
        if not chosen:
            return

        if chosen == act_new_dir:
            name, ok = QInputDialog.getText(self, "Nový priečinok", "Názov priečinka:")
            if ok and name.strip():
                try:
                    os.makedirs(os.path.join(base_dir, name.strip()), exist_ok=True)
                except Exception as e:
                    QMessageBox.critical(self, self.t("error"), str(e))
        elif act_rename and chosen == act_rename:
            old_name = os.path.basename(target_path)
            new_name, ok = QInputDialog.getText(self, "Premenovať", "Nový názov:", text=old_name)
            if ok and new_name.strip() and new_name.strip() != old_name:
                try:
                    os.rename(target_path, os.path.join(os.path.dirname(target_path), new_name.strip()))
                except Exception as e:
                    QMessageBox.critical(self, self.t("error"), str(e))
        elif act_cut and chosen == act_cut:
            self._clipboard_path = target_path
            self._clipboard_cut = True
            self.status_label.setText(f"Cut: {target_path}")
        elif act_copy and chosen == act_copy:
            self._clipboard_path = target_path
            self._clipboard_cut = False
            self.status_label.setText(f"Copied: {target_path}")
        elif act_paste and chosen == act_paste and self._clipboard_path:
            src = self._clipboard_path
            dst = os.path.join(base_dir, os.path.basename(src))
            try:
                if self._clipboard_cut:
                    shutil.move(src, dst)
                    self._clipboard_path = None
                else:
                    if os.path.isdir(src):
                        shutil.copytree(src, dst)
                    else:
                        shutil.copy2(src, dst)
                self.status_label.setText(f"Pasted to: {dst}")
            except Exception as e:
                QMessageBox.critical(self, self.t("error"), str(e))
        elif act_add_ba2 and chosen == act_add_ba2:
            selected = self._selected_fs_paths()
            if target_path not in selected:
                selected = [target_path]
            self.add_paths_to_archive(selected)
        elif act_new_gnrl and chosen == act_new_gnrl:
            self.cfg["last_src"] = base_dir
            self.create_archive(dx10=False)
        elif act_new_dx10 and chosen == act_new_dx10:
            self.cfg["last_src"] = base_dir
            self.create_archive(dx10=True)
        elif chosen == act_open_fm:
            self._open_in_file_manager(target_path, base_dir)

    @staticmethod
    def _open_in_file_manager(target_path: str, base_dir: str):
        """Cross-platform otvorenie správcu súborov (predtým xdg-open => pád na Windows)."""
        try:
            if sys.platform.startswith("win"):
                norm = os.path.normpath(target_path or base_dir)
                if os.path.exists(norm) and os.path.dirname(norm) != norm:
                    subprocess.Popen(["explorer", f"/select,{norm}"])
                else:
                    os.startfile(norm)  # type: ignore[attr-defined]
                return
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(base_dir)):
                raise OSError("Správcu súborov sa nepodarilo otvoriť.")
        except Exception as e:
            QMessageBox.warning(None, "Správca súborov", str(e))

    def _selected_fs_paths(self) -> list:
        paths = []
        for idx in self.fs_tree.selectionModel().selectedRows(0):
            p = self.fs_model.filePath(idx)
            if p and p not in paths:
                paths.append(p)
        return paths

    # ── Náhľad DDS (klik v prehliadači súborov / v obsahu archívu) ──

    def _show_inline_dds(self, data: bytes, name: str):
        try:
            inspection = ba2_core.inspect_dds(data, name)
            meta = inspection["meta"]
            info = (f"{Path(name).name}\n{meta['width']}×{meta['height']}, mip {meta['mips']}, "
                    f"DXGI {meta['dxgi']}, {len(data):,} B")
            image = None
            err = "Náhľad nie je dostupný pre tento formát."
            if inspection["complete"] and meta["width"] * meta["height"] <= 16_000_000:
                try:
                    image = self._dds_preview_image(data, inspection)
                except Exception as e:
                    err = f"Náhľad sa nepodarilo dekódovať: {e}"
            self.preview_image.set_image(image, err)
            self.preview_info.setText(info)
        except Exception as e:
            self.preview_image.set_image(None, f"Neplatný DDS: {e}")
            self.preview_info.setText(Path(name).name)
        self.preview_box.show()

    def _on_fs_current_changed(self, current, _previous):
        if not current.isValid():
            return
        path = self.fs_model.filePath(current)
        if not (os.path.isfile(path) and path.lower().endswith(".dds")):
            if not self._archive_dds_shown:
                self.preview_box.hide()
            return
        self._archive_dds_shown = False
        try:
            size = os.path.getsize(path)
            if size > DDS_INLINE_LIMIT:
                self.preview_image.set_image(None, "DDS je príliš veľký na rýchly náhľad.")
                self.preview_info.setText(f"{Path(path).name}\n{size:,} B")
                self.preview_box.show()
                return
            with open(path, "rb") as f:
                data = f.read()
        except OSError as e:
            self.preview_image.set_image(None, str(e))
            self.preview_info.setText(Path(path).name)
            self.preview_box.show()
            return
        self._show_inline_dds(data, path)

    def _on_archive_current_changed(self, current, _previous):
        if current is None or not self.current_archive:
            return
        entry = current.data(0, Qt.ItemDataRole.UserRole)
        if not entry or not (entry.dx10 or entry.name.lower().endswith(".dds")):
            return
        if entry.size > DDS_INLINE_LIMIT:
            self.preview_image.set_image(None, "DDS je príliš veľký na rýchly náhľad.")
            self.preview_info.setText(f"{entry.name}\n{entry.size:,} B")
            self.preview_box.show()
            self._archive_dds_shown = True
            return
        try:
            with open(self.current_archive.path, "rb") as f:
                data = self.current_archive.read_entry(f, entry)
        except Exception as e:
            self.preview_image.set_image(None, str(e))
            self.preview_info.setText(entry.name)
            self.preview_box.show()
            self._archive_dds_shown = True
            return
        self._show_inline_dds(data, entry.name)
        self._archive_dds_shown = True

    # ── Pridanie súborov do otvoreného BA2 ───────────────────

    def _on_files_dropped_to_archive(self, paths: list):
        ba2s = [p for p in paths if p.lower().endswith(".ba2") and os.path.isfile(p)]
        if ba2s and len(ba2s) == len(paths):
            self.open_archive_from_path(ba2s[0])
            return
        self.add_paths_to_archive(paths)

    def _collect_add_list(self, paths: list):
        """[(abs, cesta_v_archíve, koreň_nájdený)] pre súbory aj priečinky (rekurzívne)."""
        use_root = self.act_use_root.isChecked()
        out = []
        for p in paths:
            if os.path.isfile(p):
                rel, found = ba2_core.guess_archive_path(p)
                out.append((p, rel, found))
            elif os.path.isdir(p):
                for root, _, names in os.walk(p):
                    for n in names:
                        full = os.path.join(root, n)
                        rel, found = ba2_core.guess_archive_path(full, fallback_root=p, use_root=use_root)
                        out.append((full, rel, found))
        return out

    def add_paths_to_archive(self, paths: list):
        arc = self.current_archive
        if not arc:
            QMessageBox.warning(self, self.t("warning"), self.t("open_first"))
            return
        if self._thread and self._thread.isRunning():
            QMessageBox.warning(self, self.t("warning"), self.t("working"))
            return
        items = self._collect_add_list(paths)
        if arc.type == "DX10":
            skipped_nondds = [i for i in items if not i[0].lower().endswith(".dds")]
            items = [i for i in items if i[0].lower().endswith(".dds")]
        else:
            skipped_nondds = []
        items = [i for i in items if not i[0].lower().endswith(".ba2")]
        if not items:
            QMessageBox.warning(self, self.t("warning"),
                                "Vo výbere nie sú súbory vhodné pre tento archív"
                                + (" (DX10 archív prijíma iba .dds)." if arc.type == "DX10" else "."))
            return

        dlg = QDialog(self)
        dlg.setWindowTitle("Pridať do BA2 / Add to BA2")
        dlg.setMinimumWidth(560)
        lay = QVBoxLayout(dlg)
        existing = {e.name.replace("\\", "/").casefold() for e in arc.entries}
        unknown_root = sum(1 for _, _, found in items if not found)
        info = [f"Archív: {Path(arc.path).name} [{arc.type} v{arc.version}]",
                f"Súborov na pridanie: {len(items)}"]
        if skipped_nondds:
            info.append(f"Preskočených (nie .dds): {len(skipped_nondds)}")
        if unknown_root:
            info.append(f"⚠ {unknown_root} súborov nie je v priečinku Data/Textures/Meshes/…; "
                        "cesta v archíve sa odvodí z názvu priečinka. Skontroluj ju nižšie.")
        lbl = QLabel("\n".join(info))
        lbl.setWordWrap(True)
        lay.addWidget(lbl)
        form = QFormLayout()
        prefix_edit = QLineEdit()
        prefix_edit.setPlaceholderText("voliteľný prefix cesty v archíve, napr. Textures/Mod")
        form.addRow("Prefix v archíve:", prefix_edit)
        lay.addLayout(form)
        example = QLabel()
        example.setWordWrap(True)
        example.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(example)
        replace_lbl = QLabel()
        replace_lbl.setWordWrap(True)
        lay.addWidget(replace_lbl)

        def final_rel(rel: str) -> str:
            pre = prefix_edit.text().strip().replace("\\", "/").strip("/")
            return f"{pre}/{rel}" if pre else rel

        def refresh():
            exs = [final_rel(r) for _, r, _ in items[:3]]
            example.setText("Cesty v archíve (ukážka):\n  " + "\n  ".join(exs) + ("\n  …" if len(items) > 3 else ""))
            n_rep = sum(1 for _, r, _ in items if final_rel(r).casefold() in existing)
            replace_lbl.setText(f"Existujúce súbory, ktoré sa nahradia: {n_rep}" if n_rep else "")

        prefix_edit.textChanged.connect(refresh)
        refresh()
        note = QLabel("Archív sa prepíše na mieste (zapíše sa nový súbor a potom nahradí pôvodný).")
        note.setWordWrap(True)
        lay.addWidget(note)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        files = [(a, final_rel(r)) for a, r, _ in items]
        level = [0, 1, 3, 6, 9][self.comp_level_combo.currentIndex()] or 6
        arc_path = arc.path
        self._reload_after = arc_path

        def job(cb):
            res = ba2_core.add_to_ba2(arc, files, compress=None, progress=cb,
                                      path_sep="\\", comp_level=level)
            msg = (f"Pridané: {res['added']}, nahradené: {res['replaced']}, "
                   f"spolu v archíve: {res['total']}")
            if res["skipped"]:
                msg += f" (preskočených: {res['skipped']})"
            return msg

        self._run_async(job)

    def open_archive(self):
        last_dir = self.cfg.get("last_archive", str(Path.home()))
        filt = f"{self.t('dlg_open')} (*.ba2 *.BA2);;{self.t('dlg_all')} (*)"
        path, _ = QFileDialog.getOpenFileName(self, self.t("open"), last_dir, filt)
        if path:
            self.open_archive_from_path(path)

    def open_archive_from_path(self, path: str):
        try:
            arc = ba2_core.BA2Archive(path)
            arc.parse()
        except Exception as e:
            QMessageBox.critical(self, self.t("error"), str(e))
            return

        self.current_archive = arc
        if arc.type == "DX10" and arc.version in (2, 3):
            self.dx10_ver_combo.setCurrentIndex(1 if arc.version == 3 else 0)
        parent_dir = str(Path(path).parent)
        self.cfg["last_archive"] = parent_dir
        self._expand_fs_path(parent_dir)
        self._add_to_recent_files(path)

        self.setWindowTitle(f"{self.t('title')} — {Path(path).name} [{arc.type} v{arc.version}]")
        self.status_label.setText(self.t("loaded").format(len(arc.entries), arc.version, arc.type))
        self.progress_bar.setValue(0)
        self._populate_archive_tree()

    def _populate_archive_tree(self):
        self.archive_tree.clear()
        if not self.current_archive:
            return

        for entry in self.current_archive.entries:
            size_str = f"{entry.size:,}"
            packed_str = f"{entry.packed_size:,}" if entry.packed_size else "-"
            ftype = "DX10 DDS" if entry.dx10 else (entry.ext or "FILE")
            item = QTreeWidgetItem(self.archive_tree, [entry.name, ftype, size_str, packed_str])
            item.setData(0, Qt.ItemDataRole.UserRole, entry)

        self.filter_tree(self.search_input.text())

    def _on_fs_double_clicked(self, index):
        path = self.fs_model.filePath(index)
        if os.path.isfile(path) and path.lower().endswith(".ba2"):
            self.open_archive_from_path(path)

    def _on_archive_double_clicked(self, item: QTreeWidgetItem, column: int):
        entry = item.data(0, Qt.ItemDataRole.UserRole)
        if entry and ba2_audio.is_audio(entry.name):
            self.play_audio()
        elif entry and (entry.dx10 or entry.name.lower().endswith(".dds")):
            self._show_dds_preview(entry)

    @staticmethod
    def _decode_bc2(data: bytes, width: int, height: int) -> bytes:
        blocks_x = (width + 3) // 4
        blocks_y = (height + 3) // 4
        color_blocks = bytearray()
        alpha_blocks = []
        for block_index in range(blocks_x * blocks_y):
            block = data[block_index * 16:(block_index + 1) * 16]
            alpha = int.from_bytes(block[:8], "little")
            c0, c1, selectors = struct.unpack_from("<HHI", block, 8)
            if c0 <= c1:
                c0, c1 = c1, c0
                remapped = 0
                for pixel in range(16):
                    selector = (selectors >> (pixel * 2)) & 3
                    selector = (1, 0, 3, 2)[selector]
                    remapped |= selector << (pixel * 2)
                selectors = remapped
            color_blocks.extend(struct.pack("<HHI", c0, c1, selectors))
            alpha_blocks.append(alpha)

        decoded = bytearray(texture2ddecoder.decode_bc1(bytes(color_blocks), width, height))
        for by in range(blocks_y):
            for bx in range(blocks_x):
                alpha = alpha_blocks[by * blocks_x + bx]
                for py in range(4):
                    y = by * 4 + py
                    if y >= height:
                        continue
                    for px in range(4):
                        x = bx * 4 + px
                        if x < width:
                            pixel = py * 4 + px
                            decoded[(y * width + x) * 4 + 3] = ((alpha >> (pixel * 4)) & 15) * 17
        return bytes(decoded)

    @staticmethod
    def _dds_preview_image(data: bytes, inspection: dict) -> QImage:
        meta = inspection["meta"]
        width, height, dxgi = meta["width"], meta["height"], meta["dxgi"]
        body = data[inspection["header_size"]:]
        first_mip_size = ba2_core.mip_size(dxgi, width, height)
        if not first_mip_size or len(body) < first_mip_size:
            raise ba2_core.BA2Error("Nepodporovaný alebo neúplný DDS pixelový formát.")
        body = body[:first_mip_size]

        if dxgi in (70, 71, 72):
            pixels = texture2ddecoder.decode_bc1(body, width, height)
            image = QImage(pixels, width, height, width * 4, QImage.Format.Format_ARGB32)
        elif dxgi in (73, 74, 75):
            pixels = MainWindow._decode_bc2(body, width, height)
            image = QImage(pixels, width, height, width * 4, QImage.Format.Format_ARGB32)
        elif dxgi in (76, 77, 78):
            pixels = texture2ddecoder.decode_bc3(body, width, height)
            image = QImage(pixels, width, height, width * 4, QImage.Format.Format_ARGB32)
        elif dxgi in (79, 80, 81):
            pixels = texture2ddecoder.decode_bc4(body, width, height)
            image = QImage(pixels, width, height, width * 4, QImage.Format.Format_ARGB32)
        elif dxgi in (82, 83, 84):
            pixels = texture2ddecoder.decode_bc5(body, width, height)
            image = QImage(pixels, width, height, width * 4, QImage.Format.Format_ARGB32)
        elif dxgi in (94, 95, 96):
            pixels = texture2ddecoder.decode_bc6(body, width, height)
            image = QImage(pixels, width, height, width * 4, QImage.Format.Format_ARGB32)
        elif dxgi in (97, 98, 99):
            pixels = texture2ddecoder.decode_bc7(body, width, height)
            image = QImage(pixels, width, height, width * 4, QImage.Format.Format_ARGB32)
        elif dxgi in (28, 29):
            image = QImage(body, width, height, width * 4, QImage.Format.Format_RGBA8888)
        elif dxgi in (87, 91):
            image = QImage(body, width, height, width * 4, QImage.Format.Format_ARGB32)
        elif dxgi == 88:
            image = QImage(body, width, height, width * 4, QImage.Format.Format_RGB32)
        elif dxgi in (61, 65):
            image = QImage(body, width, height, width, QImage.Format.Format_Grayscale8)
        else:
            raise ba2_core.BA2Error(f"Náhľad formátu DXGI {dxgi} zatiaľ nie je podporovaný.")
        if image.isNull():
            raise ba2_core.BA2Error("DDS dekodér nedokázal vytvoriť obrázok.")
        return image.copy()

    @staticmethod
    def _convert_dds_test(image: QImage, format_name: str) -> tuple[bytes, int]:
        width, height = image.width(), image.height()
        rgba = image.convertToFormat(QImage.Format.Format_RGBA8888)
        pixel_data = rgba.constBits()
        pixel_data.setsize(rgba.sizeInBytes())
        source_pixels = bytes(pixel_data)
        stride = rgba.bytesPerLine()
        padded_width = (width + 3) // 4 * 4
        padded_height = (height + 3) // 4 * 4
        padded_pixels = bytearray(padded_width * padded_height * 4)
        for y in range(padded_height):
            source_y = min(y, height - 1)
            row = source_pixels[source_y * stride:source_y * stride + width * 4]
            if padded_width > width:
                row += row[-4:] * (padded_width - width)
            target_offset = y * padded_width * 4
            padded_pixels[target_offset:target_offset + len(row)] = row
        surface = ispc_texcomp.RGBASurface(
            bytes(padded_pixels), padded_width, padded_height, padded_width * 4
        )
        if format_name == "BC6H":
            half_pixels = bytearray(padded_width * padded_height * 8)
            for pixel_offset in range(0, len(padded_pixels), 4):
                struct.pack_into(
                    "<4e",
                    half_pixels,
                    pixel_offset * 2,
                    *(channel / 255 for channel in padded_pixels[pixel_offset:pixel_offset + 4]),
                )
            surface = ispc_texcomp.RGBASurface(
                bytes(half_pixels), padded_width, padded_height, padded_width * 8
            )
        formats = {
            "BC1": (71, lambda: ispc_texcomp.compress_blocks_bc1(surface)),
            "BC3": (77, lambda: ispc_texcomp.compress_blocks_bc3(surface)),
            "BC4": (80, lambda: ispc_texcomp.compress_blocks_bc4(surface)),
            "BC5": (83, lambda: ispc_texcomp.compress_blocks_bc5(surface)),
            "BC6H": (95, lambda: ispc_texcomp.compress_blocks_bc6h(
                surface, ispc_texcomp.BC6HEncSettings.from_profile("fast")
            )),
            "BC7": (98, lambda: ispc_texcomp.compress_blocks_bc7(
                surface, ispc_texcomp.BC7EncSettings.from_profile("alpha_fast")
            )),
        }
        dxgi, encode = formats[format_name]
        encoded = encode()
        encoded_size = ba2_core.mip_size(dxgi, width, height)
        if len(encoded) < encoded_size:
            raise ba2_core.BA2Error("BC enkodér vrátil neúplné bloky.")
        encoded = encoded[:encoded_size]
        dds = ba2_core.build_dds_header(width, height, 1, dxgi, False) + encoded
        inspection = ba2_core.inspect_dds(dds)
        if not inspection["complete"] or inspection["actual_data_size"] != inspection["expected_data_size"]:
            raise ba2_core.BA2Error("Vygenerovaná DDS hlavička nesedí s veľkosťou BC dát.")
        if MainWindow._dds_preview_image(dds, inspection).isNull():
            raise ba2_core.BA2Error("Kontrolné dekódovanie novej DDS textúry zlyhalo.")
        return dds, dxgi

    @staticmethod
    def _compression_text(entry, report: dict) -> str:
        lines = [
            f"BA2: v{report['version']} {report['archive_type']} ({report['codec']})",
            f"BA2 payload: {report['stored_size']:,} / {report['raw_size']:,} B",
        ]
        dds = report["dds"]
        if dds:
            meta = dds["meta"]
            status = "OK" if dds["complete"] else "NEÚPLNÉ DÁTA"
            if not dds["matches_archive"]:
                status += " — BA2/DDS hlavičky sa nezhodujú"
            lines.extend([
                f"DDS: {meta['width']}×{meta['height']}, {meta['mips']} mip, DXGI {meta['dxgi']}",
                f"Hlavička {dds['header_size']} B; dáta {dds['actual_data_size']:,} / "
                f"{dds['expected_data_size']:,} B — {status}",
            ])
        lines.append("Odhad veľkosti uložených BA2 chunkov (bez názvov/hlavičky):")
        for name, size in sorted(report["candidates"].items(), key=lambda item: item[1]):
            lines.append(f"  {name}: {size:,} B")
        return "\n".join(lines)

    def _show_dds_preview(self, entry):
        archive = self.current_archive
        if not archive:
            return
        if entry.size > 256 * 1024 * 1024:
            QMessageBox.warning(self, "DDS", "DDS súbor je príliš veľký na bezpečný náhľad (limit 256 MiB).")
            return

        try:
            with open(archive.path, "rb") as f:
                data = archive.read_entry(f, entry)
            inspection = ba2_core.inspect_dds(data, entry.name)
            report = ba2_core.compression_report(archive, entry)
            image = None
            preview_error = "Náhľad nie je dostupný pre tento formát."
            meta = inspection["meta"]
            if inspection["complete"] and meta["width"] * meta["height"] <= 16_000_000:
                try:
                    image = self._dds_preview_image(data, inspection)
                    preview_error = ""
                except Exception as e:
                    preview_error = f"Náhľad sa nepodarilo dekódovať: {e}"
        except Exception as e:
            QMessageBox.critical(self, self.t("error"), str(e))
            return

        dialog = QDialog(self)
        dialog.setWindowTitle(f"DDS — {entry.name}")
        dialog.setMinimumSize(780, 560)
        dialog.resize(1000, 720)
        layout = QVBoxLayout(dialog)
        image_scroll = QScrollArea()
        image_scroll.setWidgetResizable(True)
        image_label = QLabel(preview_error if image is None else "")
        image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if image is not None:
            image_label.setPixmap(QPixmap.fromImage(image).scaled(
                900, 480, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            ))
        image_scroll.setWidget(image_label)
        layout.addWidget(image_scroll, 1)

        report_box = QPlainTextEdit()
        report_box.setReadOnly(True)
        report_box.setPlainText(self._compression_text(entry, report))
        report_box.setMaximumHeight(190)
        layout.addWidget(report_box)

        compare_row = QHBoxLayout()
        compare_button = QPushButton("Porovnať s iným BA2…")
        compare_result = QLabel()
        compare_result.setWordWrap(True)
        compare_row.addWidget(compare_button)
        compare_row.addWidget(compare_result, 1)
        layout.addLayout(compare_row)

        def compare_archive():
            other_path, _ = QFileDialog.getOpenFileName(
                dialog, "Vyber BA2 vytvorený iným kompresorom", str(Path(archive.path).parent),
                "BA2 (*.ba2 *.BA2)"
            )
            if not other_path:
                return
            try:
                other = ba2_core.BA2Archive(other_path)
                other.parse()
                match = next(
                    (candidate for candidate in other.entries
                     if candidate.name.replace("\\", "/").casefold() == entry.name.replace("\\", "/").casefold()),
                    None,
                )
                if match is None:
                    compare_result.setText("Druhý archív neobsahuje DDS s rovnakou cestou.")
                    return
                other_report = ba2_core.compression_report(other, match)
                own_dds = report["dds"]["meta"]
                other_dds = other_report["dds"]["meta"] if other_report["dds"] else None
                headers_match = bool(other_dds) and all(
                    own_dds[key] == other_dds[key] for key in ("width", "height", "mips", "dxgi", "tile")
                )
                delta = other_report["stored_size"] - report["stored_size"]
                compare_result.setText(
                    f"Tento BA2: {report['stored_size']:,} B; druhý BA2 v{other.version}: "
                    f"{other_report['stored_size']:,} B; rozdiel {delta:+,} B. "
                    f"DDS hlavičky {'sedia' if headers_match else 'sa líšia'}."
                )
            except Exception as e:
                QMessageBox.critical(dialog, self.t("error"), str(e))

        compare_button.clicked.connect(compare_archive)

        conversion_row = QHBoxLayout()
        conversion_format = QComboBox()
        conversion_format.addItems(["BC1", "BC3", "BC4", "BC5", "BC6H", "BC7"])
        convert_button = QPushButton("Prekódovať mip 0 a overiť hlavičku")
        save_converted_button = QPushButton("Uložiť DDS…")
        save_converted_button.setEnabled(False)
        conversion_result = QLabel()
        conversion_result.setWordWrap(True)
        converted_data = {"value": None}

        def convert_texture():
            if image is None:
                conversion_result.setText("Najprv treba dekódovateľný DDS náhľad.")
                return
            try:
                converted, dxgi = self._convert_dds_test(image, conversion_format.currentText())
                converted_data["value"] = converted
                converted_check = ba2_core.inspect_dds(converted)
                base_size = ba2_core.mip_size(
                    inspection["meta"]["dxgi"], inspection["meta"]["width"], inspection["meta"]["height"]
                )
                delta = len(converted) - inspection["header_size"] - base_size
                conversion_result.setText(
                    f"DXGI {dxgi}, DDS hlavička {converted_check['header_size']} B je platná; "
                    f"payload {converted_check['actual_data_size']:,}/"
                    f"{converted_check['expected_data_size']:,} B. "
                    f"Veľkosť mip 0 oproti originálu: {delta:+,} B. "
                    "Výstup obsahuje iba prvý mip."
                )
                save_converted_button.setEnabled(True)
            except Exception as e:
                conversion_result.setText(f"Konverzia zlyhala: {e}")
                save_converted_button.setEnabled(False)

        def save_converted():
            if converted_data["value"] is None:
                return
            default_name = f"{Path(entry.name).stem}-test-{conversion_format.currentText()}.dds"
            default_path = str(Path(archive.path).with_name(default_name))
            output, _ = QFileDialog.getSaveFileName(dialog, "Uložiť testovaciu DDS", default_path, "DDS (*.dds)")
            if output:
                if not output.lower().endswith(".dds"):
                    output += ".dds"
                try:
                    with open(output, "wb") as target:
                        target.write(converted_data["value"])
                    conversion_result.setText(f"Uložené: {output}")
                except OSError as e:
                    QMessageBox.critical(dialog, self.t("error"), str(e))

        convert_button.clicked.connect(convert_texture)
        save_converted_button.clicked.connect(save_converted)
        conversion_row.addWidget(conversion_format)
        conversion_row.addWidget(convert_button)
        conversion_row.addWidget(save_converted_button)
        layout.addLayout(conversion_row)
        layout.addWidget(conversion_result)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.exec()

    def _add_to_recent_files(self, path: str):
        recent = self.cfg.get("recent", [])
        resolved = str(Path(path).resolve())
        recent = [f for f in recent if f != resolved]
        recent.insert(0, resolved)
        self.cfg["recent"] = recent[:10]
        save_config(self.cfg)
        self._update_recent_files_menu()

    def _update_recent_files_menu(self):
        self._recent_files_menu.clear()
        for path in self.cfg.get("recent", []):
            act = QAction(Path(path).name, self)
            act.setToolTip(path)
            act.triggered.connect(lambda checked, p=path: self.open_archive_from_path(p))
            self._recent_files_menu.addAction(act)

    def filter_tree(self, text: str):
        if not self.current_archive:
            return
        try:
            matcher = ba2_core.make_matcher(text, self.search_mode_combo.currentText())
        except Exception:
            return

        for i in range(self.archive_tree.topLevelItemCount()):
            item = self.archive_tree.topLevelItem(i)
            entry = item.data(0, Qt.ItemDataRole.UserRole)
            item.setHidden(not matcher(entry.name))

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        for url in event.mimeData().urls():
            p = url.toLocalFile()
            if p.lower().endswith(".ba2") and os.path.isfile(p):
                self.open_archive_from_path(p)
                break

    def _run_async(self, fn):
        if self._thread and self._thread.isRunning():
            QMessageBox.warning(self, self.t("warning"), self.t("working"))
            return

        self.status_label.setText(self.t("working"))
        self.progress_bar.setValue(0)
        self._thread = QThread()
        self._worker = TaskWorker(fn)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished.connect(self._on_finished)
        self._worker.finished.connect(self._thread.quit)
        self._thread.start()

    def _on_progress(self, current: int, total: int):
        if total > 0:
            self.progress_bar.setMaximum(total)
            self.progress_bar.setValue(current)

    def _on_finished(self, success: bool, message: str):
        reload_path, self._reload_after = self._reload_after, None
        if success and reload_path and os.path.isfile(reload_path):
            self.open_archive_from_path(reload_path)
        self.status_label.setText(message)
        if success:
            QMessageBox.information(self, self.t("done"), message)
        else:
            QMessageBox.critical(self, self.t("error"), message)

    def _selected_entries(self):
        if not self.current_archive:
            return []
        items = self.archive_tree.selectedItems()
        if items:
            return [it.data(0, Qt.ItemDataRole.UserRole) for it in items]
        visible = []
        for i in range(self.archive_tree.topLevelItemCount()):
            it = self.archive_tree.topLevelItem(i)
            if not it.isHidden():
                visible.append(it.data(0, Qt.ItemDataRole.UserRole))
        return visible

    def extract_all(self):
        if not self.current_archive:
            QMessageBox.warning(self, self.t("warning"), self.t("open_first"))
            return
        self._do_extract(self.current_archive.entries)

    def extract_selected(self):
        if not self.current_archive:
            QMessageBox.warning(self, self.t("warning"), self.t("open_first"))
            return
        entries = self._selected_entries()
        if not entries:
            QMessageBox.warning(self, self.t("warning"), self.t("nothing_sel"))
            return
        self._do_extract(entries)

    def _do_extract(self, entries):
        out_dir = QFileDialog.getExistingDirectory(
            self, self.t("dlg_out"), self.cfg.get("last_dst", str(Path.home()))
        )
        if not out_dir:
            return
        self.cfg["last_dst"] = out_dir
        save_config(self.cfg)

        arc = self.current_archive
        also_zip = self.also_zip_cb.isChecked()
        sep = "\\" 
        exported_tmpl = self.t("exported")

        def job(cb):
            count = arc.extract(entries, out_dir, progress=cb)
            msg = exported_tmpl.format(count)
            if also_zip:
                zip_path = os.path.join(out_dir, Path(arc.path).stem + ".zip")
                ba2_core.zip_entries(arc, entries, zip_path, path_sep="/" )
                msg += f"\nZIP: {zip_path}"
            return msg

        self._run_async(job)

    def zip_selected(self):
        if not self.current_archive:
            QMessageBox.warning(self, self.t("warning"), self.t("open_first"))
            return
        entries = self._selected_entries()
        if not entries:
            QMessageBox.warning(self, self.t("warning"), self.t("nothing_sel"))
            return
        default_zip = os.path.join(
            self.cfg.get("last_dst", str(Path.home())), Path(self.current_archive.path).stem + ".zip"
        )
        zip_path, _ = QFileDialog.getSaveFileName(self, "ZIP", default_zip, "ZIP (*.zip)")
        if not zip_path:
            return
        arc = self.current_archive
        sep = "\\" 

        def job(cb):
            n = ba2_core.zip_entries(arc, entries, zip_path, progress=cb, path_sep="/" )
            return f"ZIP ({n}): {zip_path}"

        self._run_async(job)

    def repack_archive(self):
        if not self.current_archive:
            QMessageBox.warning(self, self.t("warning"), self.t("open_first"))
            return
        entries = self._selected_entries()
        out_path, _ = QFileDialog.getSaveFileName(
            self, self.t("dlg_save"), self.cfg.get("last_dst", str(Path.home())), "BA2 (*.ba2)"
        )
        if not out_path:
            return
        arc = self.current_archive
        compress = self.act_compress.isChecked()
        sep = "\\" 
        use_dx10_v3 = (
            arc.type == "DX10" and arc.version in (2, 3)
            and self.dx10_ver_combo.currentIndex() == 1
        )
        repacked_tmpl = self.t("repacked")

        def job(cb):
            c_on, c_lvl = self._selected_comp_params()
            n = ba2_core.repack_ba2(
                arc, entries, out_path, compress=c_on, progress=cb, path_sep="\\",
                comp_level=c_lvl, dx10_v3=use_dx10_v3
            )
            return repacked_tmpl.format(n, out_path)

        self._run_async(job)

    def create_archive(self, dx10: bool = False):
        dlg = QDialog(self)
        dlg.setWindowTitle(f"{self.t('pack')} ({'DX10' if dx10 else 'GNRL'})")
        dlg.setMinimumSize(820, 600)
        dlg.resize(1000, 760)
        form = QFormLayout(dlg)

        archive_target_combo = QComboBox()
        archive_target_combo.addItems([
            "Starfield (BA2 v2 / DX10 v3)",
            "Fallout 4 / Fallout 76 (BA2 v1)",
            "Fallout 4 Next-Gen (BA2 v8)",
        ])
        saved_target = self.cfg.get("ba2_target", 0)
        archive_target_combo.setCurrentIndex(
            saved_target if isinstance(saved_target, int) and saved_target in range(3) else 0
        )

        src_edit = QLineEdit(self.cfg.get("last_src", str(Path.home())))
        btn_src = QPushButton(self.t("browse"))
        row_src = QHBoxLayout()
        row_src.addWidget(src_edit, 1)
        row_src.addWidget(btn_src)

        source_root = "" if os.name == "nt" else QDir.rootPath()
        source_model = QFileSystemModel(dlg)
        source_model.setRootPath(source_root)
        source_model.setFilter(
            QDir.Filter.AllDirs | QDir.Filter.NoDotAndDotDot
            | QDir.Filter.Hidden | QDir.Filter.System
        )
        source_tree = QTreeView()
        source_tree.setModel(source_model)
        source_tree.setRootIndex(source_model.index(source_root))
        source_tree.setHeaderHidden(True)
        source_tree.setMinimumHeight(320)
        for col in range(1, source_model.columnCount()):
            source_tree.hideColumn(col)

        default_out = str(Path(self.cfg.get("last_dst", str(Path.home()))) / ("Archive - Textures.ba2" if dx10 else "Archive - Main.ba2"))
        dst_edit = QLineEdit(default_out)
        btn_dst = QPushButton(self.t("browse"))
        row_dst = QHBoxLayout()
        row_dst.addWidget(dst_edit, 1)
        row_dst.addWidget(btn_dst)

        chk_root = QCheckBox(self.t("use_root"))
        chk_root.setChecked(self.act_use_root.isChecked())

        lbl_preview = QLabel("")
        lbl_preview.setStyleSheet("color: #888; font-style: italic;")

        def set_source_dir(path: str):
            src_edit.setText(path)
            folder_name = Path(path).name or "Archive"
            suffix = " - Textures.ba2" if dx10 else " - Main.ba2"
            dst_dir = str(Path(dst_edit.text()).parent) if dst_edit.text() else self.cfg.get("last_dst", str(Path.home()))
            dst_edit.setText(str(Path(dst_dir) / (folder_name + suffix)))

        def update_preview():
            s = src_edit.text().strip()
            ex = ba2_core.example_path(s, use_root=chk_root.isChecked()) if s and os.path.isdir(s) else None
            lbl_preview.setText(f"Archive path example: {ex}" if ex else "Select a valid source folder...")

        def pick_src():
            d = QFileDialog.getExistingDirectory(dlg, self.t("dlg_src"), src_edit.text() or str(Path.home()))
            if d:
                set_source_dir(d)

        def on_source_directory_changed(index, _previous):
            if index.isValid():
                set_source_dir(source_model.filePath(index))

        source_dir = Path(src_edit.text()).expanduser()
        if source_dir.is_dir():
            for directory in reversed((source_dir, *source_dir.parents)):
                index = source_model.index(str(directory))
                if index.isValid():
                    source_tree.expand(index)
            source_index = source_model.index(str(source_dir))
            if source_index.isValid():
                source_tree.setCurrentIndex(source_index)
                source_tree.scrollTo(source_index)
        source_tree.selectionModel().currentChanged.connect(on_source_directory_changed)

        def pick_dst():
            f, _ = QFileDialog.getSaveFileName(dlg, self.t("dlg_save"), dst_edit.text() or str(Path.home()), "BA2 (*.ba2)")
            if f:
                if not f.lower().endswith(".ba2"):
                    f += ".ba2"
                dst_edit.setText(f)

        btn_src.clicked.connect(pick_src)
        btn_dst.clicked.connect(pick_dst)
        src_edit.textChanged.connect(update_preview)
        chk_root.toggled.connect(update_preview)
        update_preview()

        form.addRow(self.t("src"), row_src)
        folder_group = QGroupBox(self.t("folders"))
        folder_layout = QVBoxLayout(folder_group)
        folder_layout.addWidget(source_tree)
        form.addRow(folder_group)
        form.addRow(self.t("ba2_target"), archive_target_combo)
        form.addRow(self.t("dst"), row_dst)
        form.addRow("", chk_root)
        form.addRow("", lbl_preview)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)

        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        src_dir = src_edit.text().strip()
        out_path = dst_edit.text().strip()
        if not src_dir or not os.path.isdir(src_dir):
            QMessageBox.warning(self, self.t("warning"), self.t("bad_src"))
            return
        if not out_path:
            QMessageBox.warning(self, self.t("warning"), self.t("bad_dst"))
            return
        if not out_path.lower().endswith(".ba2"):
            out_path += ".ba2"

        use_root = chk_root.isChecked()
        self.act_use_root.setChecked(use_root)
        self.cfg["last_src"] = src_dir
        self.cfg["last_dst"] = str(Path(out_path).parent)
        self.cfg["use_root"] = use_root
        self.cfg["ba2_target"] = archive_target_combo.currentIndex()
        save_config(self.cfg)

        if dx10:
            try:
                tmp_files = ba2_core.collect_files(src_dir, use_root=use_root)
                warns = ba2_core.inspect_dx10_warnings(tmp_files)
            except ba2_core.BA2Error as e:
                QMessageBox.warning(self, self.t("warning"), str(e))
                return
            if warns:
                msg = (
                    "Oficiálne tieto súbory alebo DDS formáty nie sú štandardne podporované v DX10 archíve:\n\n"
                    + "\n".join(warns[:6])
                    + "\n\nChcete napriek tomu pokračovať v balení?"
                )
                ans = QMessageBox.question(
                    self, self.t("warning"), msg,
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No
                )
                if ans != QMessageBox.StandardButton.Yes:
                    return

        c_on, c_lvl = self._selected_comp_params()
        ba2_version = (2, 1, 8)[archive_target_combo.currentIndex()]
        dx10_v3 = dx10 and ba2_version == 2 and self.dx10_ver_combo.currentIndex() == 1
        if dx10_v3:
            ba2_version = 3
        created_tmpl = self.t("created")

        def job(cb):
            files = ba2_core.collect_files(src_dir, use_root=use_root)
            if not files:
                raise ba2_core.BA2Error("No files found in selected folder.")
            if dx10:
                ba2_core.create_ba2_dx10(
                    files, out_path, compress=c_on, progress=cb,
                    path_sep="\\", comp_level=c_lvl, dx10_v3=dx10_v3,
                    ba2_version=ba2_version
                )
            else:
                ba2_core.create_ba2(
                    files, out_path, compress=c_on, progress=cb,
                    path_sep="\\", comp_level=c_lvl, ba2_version=ba2_version
                )
            return created_tmpl.format(out_path)

        self._run_async(job)

    def play_audio(self):
        if not self.current_archive:
            return
        items = self.archive_tree.selectedItems()
        if not items:
            QMessageBox.information(self, "Audio", "Select an audio file (.wem, .wav, .ogg) first.")
            return
        entry = items[0].data(0, Qt.ItemDataRole.UserRole)
        if not ba2_audio.is_audio(entry.name):
            QMessageBox.warning(self, self.t("warning"), f"Not an audio file:\n{entry.name}")
            return

        try:
            self.status_label.setText(f"Decoding: {entry.name}…")
            QApplication.processEvents()
            with open(self.current_archive.path, "rb") as f:
                data = self.current_archive.read_entry(f, entry)
            wav_path = ba2_audio.decode_to_wav(data, entry.name, self.audio_tmp_dir)
            self.audio_player.play(wav_path)
            self.status_label.setText(f"Playing: {entry.name}")
        except Exception as e:
            self.status_label.setText("Audio error")
            QMessageBox.critical(self, self.t("error"), str(e))

    def stop_audio(self):
        self.audio_player.stop()
        self.status_label.setText(self.t("ready"))


def _install_excepthook():
    """Neošetrená výnimka v slote by v PyQt6 ukončila celý program; zobrazíme ju v dialógu."""
    import traceback

    def hook(exc_type, exc, tb):
        traceback.print_exception(exc_type, exc, tb)
        try:
            QMessageBox.critical(None, "Error", f"{exc_type.__name__}: {exc}")
        except Exception:
            pass

    sys.excepthook = hook


def main():
    app = QApplication(sys.argv)
    app.setWindowIcon(_load_app_icon())
    _install_excepthook()
    app.setStyle("Fusion")
    window = MainWindow()
    window.show()
    if len(sys.argv) > 1 and os.path.isfile(sys.argv[1]):
        window.open_archive_from_path(sys.argv[1])
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
