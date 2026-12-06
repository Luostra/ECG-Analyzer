import sys

from PySide6.QtCore import QThreadPool
from PySide6.QtWidgets import QApplication

from ecg_analyzer.ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    exit_code = app.exec()
    QThreadPool.globalInstance().waitForDone()
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
