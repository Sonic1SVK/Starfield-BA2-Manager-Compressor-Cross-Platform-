import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication
import ba2_gui


def main():
    app = QApplication.instance() or QApplication(sys.argv)
    win = ba2_gui.MainWindow()
    assert win.windowTitle()
    win.close()
    print("GUI smoke test passed.")


if __name__ == "__main__":
    main()

