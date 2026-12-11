#!/usr/bin/env python3
import os, sys, tempfile, time
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QMessageBox, QDialog
import ba2_core, ba2_gui

app = QApplication.instance() or QApplication(sys.argv)

# Automaticky potvrdi kazdy QMessageBox (OK / Yes) pocas testu
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)

def wait_worker(win, timeout=10.0):
    t0 = time.time()
    while win._thread and win._thread.isRunning():
        app.processEvents()
        time.sleep(0.02)
        if time.time() - t0 > timeout:
            raise TimeoutError("Worker prekrocil casovy limit")
    app.processEvents()

with tempfile.TemporaryDirectory() as tmp:
    src = os.path.join(tmp, "mod_src")
    os.makedirs(os.path.join(src, "textures/test"))
    os.makedirs(os.path.join(src, "sound/voice/mod.esm"))
    os.makedirs(os.path.join(src, "scripts"))

    dxt_data = ba2_core.build_dds_header(64, 64, 1, 71, False, legacy=True) + (b"\xAA\x55\x11\x22" * 512)
    r8_data  = ba2_core.build_dds_header(32, 32, 1, 61, False, legacy=False) + (b"\x80" * 1024)
    wem_data = b"RIFF" + (b"\x12\x34\x56\x78" * 1024)
    pex_data = b"FAUX_PEX_" + (b"ABCD1234" * 1024)

    open(os.path.join(src, "textures/test/diffuse.dds"), "wb").write(dxt_data)
    open(os.path.join(src, "textures/test/face_ao.dds"), "wb").write(r8_data)
    open(os.path.join(src, "sound/voice/mod.esm/000001.wem"), "wb").write(wem_data)
    open(os.path.join(src, "scripts/amber.pex"), "wb").write(pex_data)

    win = ba2_gui.MainWindow()
    win.show()
    app.processEvents()

    assert win.fs_model.rootPath() == ("" if os.name == "nt" else ba2_gui.QDir.rootPath())
    assert (not win.fs_tree.rootIndex().isValid() if os.name == "nt" else win.fs_tree.rootIndex().isValid())
    assert win.fs_model.filePath(win.fs_tree.rootIndex()) == "" if os.name == "nt" else os.path.normcase(os.path.normpath(win.fs_model.filePath(win.fs_tree.rootIndex()))) == os.path.normcase(os.path.normpath(ba2_gui.QDir.rootPath()))
    assert win.fs_model.filter() & ba2_gui.QDir.Filter.AllDirs
    assert win.fs_tree.rootIsDecorated() and win.fs_tree.itemsExpandable()
    root_index = win.fs_tree.rootIndex()
    deadline = time.monotonic() + 5
    while win.fs_model.rowCount(root_index) == 0 and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.02)
    root_dirs = [
        win.fs_model.fileName(win.fs_model.index(row, 0, root_index))
        for row in range(win.fs_model.rowCount(root_index))
        if win.fs_model.isDir(win.fs_model.index(row, 0, root_index))
    ]
    assert root_dirs, f"Filesystem root has no visible directory nodes: {root_dirs}"
    browser_root = win.fs_model.setRootPath(tmp)
    win.fs_tree.setRootIndex(browser_root)
    deadline = time.monotonic() + 5
    while win.fs_model.rowCount(browser_root) == 0 and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.02)
    visible_dirs = [
        win.fs_model.fileName(win.fs_model.index(row, 0, browser_root))
        for row in range(win.fs_model.rowCount(browser_root))
        if win.fs_model.isDir(win.fs_model.index(row, 0, browser_root))
    ]
    assert "mod_src" in visible_dirs, f"Folder tree did not show directories: {visible_dirs}"

    # 1. Prepnutie jazyka na SK a urovne kompresie na lvl 9 (index 4)
    win._switch_language("sk")
    win.comp_level_combo.setCurrentIndex(4)
    win.dx10_ver_combo.setCurrentIndex(0)  # DX10 v2 (zlib)
    app.processEvents()
    assert "Kompresia:" in win.lbl_comp.text()
    sk_labels = ba2_gui.ba2_lang.get("sk")
    assert win.fs_group.title() == sk_labels["file_browser"]
    assert win.archive_group.title() == sk_labels["archive_contents"]
    print("[GUI OK] 1/6 Jazyk SK + roletka Kompresia lvl 9 + DX10 v2")

    # 2. Simulacia kliknutia na 'Vytvorit BA2 (GNRL)' a vyplnenie dialogu
    gnrl_out = os.path.join(tmp, "AutoTest - Main.ba2")
    gnrl_dialog_errors = []

    def fill_gnrl_dialog():
        dlg = app.activeModalWidget()
        if isinstance(dlg, QDialog):
            try:
                edits = dlg.findChildren(ba2_gui.QLineEdit)
                tree = dlg.findChild(ba2_gui.QTreeView)
                assert tree is not None
                assert (not tree.rootIndex().isValid() if os.name == "nt" else tree.rootIndex().isValid()), "Folder tree has no valid platform root"
                assert any(
                    group.title() == sk_labels["folders"]
                    for group in dlg.findChildren(ba2_gui.QGroupBox)
                )
                assert any(
                    label.text() == sk_labels["ba2_target"]
                    for label in dlg.findChildren(ba2_gui.QLabel)
                )
                assert dlg.width() >= 820
                assert tree.model().filter() & ba2_gui.QDir.Filter.Hidden
                if os.name != "nt":
                    tree.setCurrentIndex(tree.model().index(src))
                    assert os.path.normcase(os.path.normpath(edits[0].text())) == os.path.normcase(
                        os.path.normpath(src)
                    )
                edits[0].setText(src)
                edits[1].setText(gnrl_out)
                dlg.accept()
            except Exception as error:
                gnrl_dialog_errors.append(error)
                dlg.reject()
    QTimer.singleShot(100, fill_gnrl_dialog)
    QTest.mouseClick(win.btn_create_gnrl, Qt.MouseButton.LeftButton)
    assert not gnrl_dialog_errors, f"Source-folder dialog failed: {gnrl_dialog_errors}"
    wait_worker(win)
    assert os.path.exists(gnrl_out)
    print("[GUI OK] 2/6 Klik na Create BA2 (GNRL) -> zabaleny archív")

    # 3. Simulacia kliknutia na 'Vytvorit BA2 (DX10)' (vratane automatickeho potvrdenia varovania)
    dx10_out = os.path.join(tmp, "AutoTest - Textures.ba2")
    def fill_dx10_dialog():
        dlg = app.activeModalWidget()
        if isinstance(dlg, QDialog):
            edits = dlg.findChildren(ba2_gui.QLineEdit)
            edits[0].setText(src)
            edits[1].setText(dx10_out)
            dlg.accept()
    QTimer.singleShot(100, fill_dx10_dialog)
    QTest.mouseClick(win.btn_create_dx10, Qt.MouseButton.LeftButton)
    wait_worker(win)
    assert os.path.exists(dx10_out)
    print("[GUI OK] 3/6 Klik na Create BA2 (DX10) + varovanie -> zabalene textury")

    # 4. Otvorenie zabaleneho DX10 archivu v GUI strome + filtrovanie cez Search
    win.open_archive_from_path(dx10_out)
    app.processEvents()
    assert win.archive_tree.topLevelItemCount() == 2
    QTest.keyClicks(win.search_input, "face_ao")
    app.processEvents()
    visible = sum(1 for i in range(win.archive_tree.topLevelItemCount()) if not win.archive_tree.topLevelItem(i).isHidden())
    assert visible == 1
    print("[GUI OK] 4/6 Otvorenie DX10 v GUI strome + live vyhladavanie 'face_ao'")

    # 5. Export vsetkeho z otvoreneho DX10 archivu
    ext_dir = os.path.join(tmp, "extracted")
    os.makedirs(ext_dir)
    ba2_gui.QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: ext_dir)
    QTest.mouseClick(win.btn_extract_all, Qt.MouseButton.LeftButton)
    wait_worker(win)
    assert os.path.exists(os.path.join(ext_dir, "textures/test/diffuse.dds"))
    print("[GUI OK] 5/6 Klik na Exportovat vsetko -> DDS subory rozbalene")

    # 6. Otvorenie DDS nahladu, porovnanie BA2, prevod BC6H a ulozenie vysledku.
    other_ba2 = os.path.join(tmp, "Other compressor.ba2")
    ba2_core.create_ba2_dx10(ba2_core.collect_files(src), other_ba2, compress=True)
    win.search_input.clear()
    app.processEvents()
    item = next(
        win.archive_tree.topLevelItem(i)
        for i in range(win.archive_tree.topLevelItemCount())
        if win.archive_tree.topLevelItem(i).data(0, Qt.ItemDataRole.UserRole).name
        == "textures/test/diffuse.dds"
    )
    converted_path = os.path.join(tmp, "diffuse-test-BC6H.dds")
    dialog_errors = []
    dialog_opened = {"value": False}

    def exercise_dds_dialog():
        dlg = app.activeModalWidget()
        try:
            assert isinstance(dlg, QDialog)
            dialog_opened["value"] = True
            image_labels = [
                label for label in dlg.findChildren(ba2_gui.QLabel)
                if label.pixmap() is not None and not label.pixmap().isNull()
            ]
            assert image_labels, "DDS náhľad sa nevykreslil"

            ba2_gui.QFileDialog.getOpenFileName = staticmethod(
                lambda *a, **k: (other_ba2, "")
            )
            compare_button = next(
                button for button in dlg.findChildren(ba2_gui.QPushButton)
                if button.text() == "Porovnať s iným BA2…"
            )
            compare_button.click()
            assert any(
                "DDS hlavičky sedia" in label.text()
                for label in dlg.findChildren(ba2_gui.QLabel)
            ), "Porovnanie BA2 neoverilo zhodu hlavičiek"

            conversion_format = dlg.findChild(ba2_gui.QComboBox)
            conversion_format.setCurrentText("BC6H")
            convert_button = next(
                button for button in dlg.findChildren(ba2_gui.QPushButton)
                if button.text() == "Prekódovať mip 0 a overiť hlavičku"
            )
            convert_button.click()
            assert any(
                "DXGI 95" in label.text() and "payload" in label.text()
                for label in dlg.findChildren(ba2_gui.QLabel)
            ), "Konverzia BC6H neoverila výstupný payload"

            ba2_gui.QFileDialog.getSaveFileName = staticmethod(
                lambda *a, **k: (converted_path, "")
            )
            save_button = next(
                button for button in dlg.findChildren(ba2_gui.QPushButton)
                if button.text() == "Uložiť DDS…"
            )
            assert save_button.isEnabled()
            save_button.click()
            dlg.reject()
        except Exception as error:
            dialog_errors.append(error)
            if isinstance(dlg, QDialog):
                dlg.reject()

    QTimer.singleShot(100, exercise_dds_dialog)
    win.archive_tree.itemDoubleClicked.emit(item, 0)
    assert dialog_opened["value"], "DDS náhľad sa neotvoril cez udalosť dvojkliku"
    assert not dialog_errors, dialog_errors
    with open(converted_path, "rb") as converted_file:
        converted_inspection = ba2_core.inspect_dds(converted_file.read())
    assert converted_inspection["complete"]
    assert converted_inspection["meta"]["dxgi"] == 95
    print("[GUI OK] 6/6 DDS náhľad + porovnanie BA2 + BC6H prevod/export")

    win.close()
    print("\n=== KOMPLETNY AUTONOMNY GUI TEST PREBEHOL NA 100 % ===")
