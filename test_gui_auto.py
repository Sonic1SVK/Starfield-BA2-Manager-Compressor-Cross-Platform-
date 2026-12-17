import os, sys
from PyQt6.QtCore import qInstallMessageHandler
from PyQt6.QtWidgets import QApplication
import ba2_gui
qInstallMessageHandler(lambda m, c, msg: None if "propagateSizeHints" in msg else print(msg, file=sys.stderr))
app = QApplication.instance() or QApplication(sys.argv)
win = ba2_gui.MainWindow()
assert win.windowTitle()
win.close()
print("GUI smoke test passed.")
os._exit(0)
