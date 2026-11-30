#!/usr/bin/env python3
"""BA2 Manager — PyQt6 GUI for Starfield/Constellation BA2 archives."""

import json
import locale
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PyQt6.QtCore import Qt, QThread, QObject, pyqtSignal, QDir
from PyQt6.QtGui import QAction, QDragEnterEvent, QDropEvent, QFileSystemModel
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QMenu, QTreeView, QTreeWidget, QTreeWidgetItem, QPushButton,
    QLabel, QLineEdit, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QCheckBox, QProgressBar,
    QFileDialog, QMessageBox, QSplitter, QGroupBox, QToolBar,
    QAbstractItemView, QHeaderView, QInputDialog,
)

import ba2_core
import ba2_audio
import ba2_lang

CONFIG_FILE = Path(__file__).parent / "ba2_gui.cfg"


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

        self.fs_group = QGroupBox("File Browser")
        fs_layout = QVBoxLayout(self.fs_group)
        self.fs_model = QFileSystemModel()
        start_dir = self.cfg.get("dir_open") or self.cfg.get("last_archive") or str(Path.home())
        self.fs_model.setRootPath("/")
        self.fs_model.setFilter(QDir.Filter.AllDirs | QDir.Filter.Files | QDir.Filter.NoDotAndDotDot)

        self.fs_tree = QTreeView()
        self.fs_tree.setModel(self.fs_model)
        self.fs_tree.setRootIndex(self.fs_model.index("/"))
        self.fs_tree.scrollTo(self.fs_model.index(start_dir))
        self.fs_tree.expand(self.fs_model.index(start_dir))
        self.fs_tree.setHeaderHidden(True)
        for col in range(1, self.fs_model.columnCount()):
            self.fs_tree.hideColumn(col)
        self.fs_tree.doubleClicked.connect(self._on_fs_double_clicked)
        self.fs_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.fs_tree.customContextMenuRequested.connect(self._on_fs_context_menu)
        fs_layout.addWidget(self.fs_tree)
        splitter.addWidget(self.fs_group)

        self.archive_group = QGroupBox("Archive Contents")
        archive_layout = QVBoxLayout(self.archive_group)
        self.archive_tree = QTreeWidget()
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
        act_cut = menu.addAction("✂️ Vystrihnúť / Cut") if index.isValid() else None
        act_copy = menu.addAction("📋 Kopírovať / Copy") if index.isValid() else None
        act_paste = menu.addAction("📥 Vložiť / Paste") if self._clipboard_path else None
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
        elif chosen == act_open_fm:
            subprocess.Popen(["xdg-open", base_dir])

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
        parent_dir = str(Path(path).parent)
        self.cfg["last_archive"] = parent_dir
        self.fs_tree.scrollTo(self.fs_model.index(parent_dir))
        self.fs_tree.expand(self.fs_model.index(parent_dir))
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
        repacked_tmpl = self.t("repacked")

        def job(cb):
            c_on, c_lvl = self._selected_comp_params(); n = ba2_core.repack_ba2(arc, entries, out_path, compress=c_on, progress=cb, path_sep="\\", comp_level=c_lvl, dx10_v3=(self.dx10_ver_combo.currentIndex() == 1))
            return repacked_tmpl.format(n, out_path)

        self._run_async(job)

    def create_archive(self, dx10: bool = False):
        dlg = QDialog(self)
        dlg.setWindowTitle(f"{self.t('pack')} ({'DX10' if dx10 else 'GNRL'})")
        dlg.setMinimumWidth(540)
        form = QFormLayout(dlg)

        src_edit = QLineEdit(self.cfg.get("last_src", str(Path.home())))
        btn_src = QPushButton(self.t("browse"))
        row_src = QHBoxLayout()
        row_src.addWidget(src_edit, 1)
        row_src.addWidget(btn_src)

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

        def update_preview():
            s = src_edit.text().strip()
            ex = ba2_core.example_path(s, use_root=chk_root.isChecked()) if s and os.path.isdir(s) else None
            lbl_preview.setText(f"Archive path example: {ex}" if ex else "Select a valid source folder...")

        def pick_src():
            d = QFileDialog.getExistingDirectory(dlg, self.t("dlg_src"), src_edit.text() or str(Path.home()))
            if d:
                src_edit.setText(d)
                folder_name = Path(d).name or "Archive"
                suffix = " - Textures.ba2" if dx10 else " - Main.ba2"
                dst_dir = str(Path(dst_edit.text()).parent) if dst_edit.text() else self.cfg.get("last_dst", str(Path.home()))
                dst_edit.setText(str(Path(dst_dir) / (folder_name + suffix)))
                update_preview()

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
        dx10_v3 = (self.dx10_ver_combo.currentIndex() == 1)
        created_tmpl = self.t("created")

        def job(cb):
            files = ba2_core.collect_files(src_dir, use_root=use_root)
            if not files:
                raise ba2_core.BA2Error("No files found in selected folder.")
            if dx10:
                ba2_core.create_ba2_dx10(
                    files, out_path, compress=c_on, progress=cb,
                    path_sep="\\", comp_level=c_lvl, dx10_v3=dx10_v3
                )
            else:
                ba2_core.create_ba2(
                    files, out_path, compress=c_on, progress=cb,
                    path_sep="\\", comp_level=c_lvl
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


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = MainWindow()
    window.show()
    if len(sys.argv) > 1 and os.path.isfile(sys.argv[1]):
        window.open_archive_from_path(sys.argv[1])
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
