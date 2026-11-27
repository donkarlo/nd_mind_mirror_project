"""Run the selected Python document in an interactive Ubuntu terminal."""

import os
from pathlib import Path
import subprocess

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap, QPolygon
from PySide6.QtWidgets import QMessageBox


class PythonScriptRunner:
    def __init__(self, window) -> None:
        self._window = window
        pixmap = QPixmap(20, 20)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#28a745"))
        painter.drawPolygon(QPolygon([QPoint(5, 2), QPoint(18, 10), QPoint(5, 18)]))
        painter.end()
        self._icon = QIcon(pixmap)

    def add_action(self, menu, path: Path) -> None:
        if path.suffix.lower() == ".py" and path.is_file():
            action = menu.addAction(self._icon, "Run Python")
            action.setIconVisibleInMenu(True)
            action.triggered.connect(lambda: self.run(path))

    def run(self, path: Path) -> None:
        window = self._window
        environment = window._app_settings.python_virtual_environment
        interpreter = environment / "bin" / "python"
        if not interpreter.is_file() or not os.access(interpreter, os.X_OK):
            QMessageBox.warning(window, "Run Python", f"Check python.virtual_environment in settings.yaml.\nMissing or unusable interpreter: {interpreter}")
            return

        panel = window._editor_panel
        if panel.is_path_modified(path):
            content = panel.content_for_path(path)
            if content is None or not window._save_document(path, content, show_error=True):
                return
            panel.mark_saved(path)

        # Pass paths as separate arguments, including through the terminal's shell.
        command = [
            "gnome-terminal", "--working-directory", str(path.parent), "--",
            "/usr/bin/env", "-u", "PYTHONHOME", f"VIRTUAL_ENV={environment}",
            f"PATH={environment / 'bin'}:{os.environ.get('PATH', os.defpath)}",
            "/bin/sh", "-c",
            '"$1" "$2"; status=$?; printf "\\nExit code: %s\\nPress Enter to close. " "$status"; read -r reply',
            "mind-mirror", str(interpreter), str(path),
        ]
        try:
            subprocess.Popen(command)
        except OSError as error:
            QMessageBox.warning(window, "Run Python", str(error))
