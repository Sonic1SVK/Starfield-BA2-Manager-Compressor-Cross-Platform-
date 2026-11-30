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

    # 1. Prepnutie jazyka na SK a urovne kompresie na lvl 9 (index 4)
    win._switch_language("sk")
    win.comp_level_combo.setCurrentIndex(4)
    win.dx10_ver_combo.setCurrentIndex(0)  # DX10 v2 (zlib)
    app.processEvents()
    assert "Kompresia:" in win.lbl_comp.text()
    print("[GUI OK] 1/5 Jazyk SK + roletka Kompresia lvl 9 + DX10 v2")

    # 2. Simulacia kliknutia na 'Vytvorit BA2 (GNRL)' a vyplnenie dialogu
    gnrl_out = os.path.join(tmp, "AutoTest - Main.ba2")
    def fill_gnrl_dialog():
        dlg = app.activeModalWidget()
        if isinstance(dlg, QDialog):
            edits = dlg.findChildren(ba2_gui.QLineEdit)
            edits[0].setText(src)
            edits[1].setText(gnrl_out)
            dlg.accept()
    QTimer.singleShot(100, fill_gnrl_dialog)
    QTest.mouseClick(win.btn_create_gnrl, Qt.MouseButton.LeftButton)
    wait_worker(win)
    assert os.path.exists(gnrl_out)
    print("[GUI OK] 2/5 Klik na Create BA2 (GNRL) -> zabaleny archív")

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
    print("[GUI OK] 3/5 Klik na Create BA2 (DX10) + varovanie -> zabalene textury")

    # 4. Otvorenie zabaleneho DX10 archivu v GUI strome + filtrovanie cez Search
    win.open_archive_from_path(dx10_out)
    app.processEvents()
    assert win.archive_tree.topLevelItemCount() == 2
    QTest.keyClicks(win.search_input, "face_ao")
    app.processEvents()
    visible = sum(1 for i in range(win.archive_tree.topLevelItemCount()) if not win.archive_tree.topLevelItem(i).isHidden())
    assert visible == 1
    print("[GUI OK] 4/5 Otvorenie DX10 v GUI strome + live vyhladavanie 'face_ao'")

    # 5. Export vsetkeho z otvoreneho DX10 archivu
    ext_dir = os.path.join(tmp, "extracted")
    os.makedirs(ext_dir)
    ba2_gui.QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: ext_dir)
    QTest.mouseClick(win.btn_extract_all, Qt.MouseButton.LeftButton)
    wait_worker(win)
    assert os.path.exists(os.path.join(ext_dir, "textures/test/diffuse.dds"))
    print("[GUI OK] 5/5 Klik na Exportovat vsetko -> DDS subory rozbalene")

    win.close()
    print("\n=== KOMPLETNY AUTONOMNY GUI TEST PREBEHOL NA 100 % ===")
