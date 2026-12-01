"""Independent title editing must preserve source syntax and native undo."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt, QTimer, QCoreApplication, QEvent
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QApplication, QTextEdit

from nd_mind_mirror.ui.editor.latex.source.heading_argument_controller import HeadingArgumentController
from nd_mind_mirror.ui.editor.latex.source.heading_argument_dialog import HeadingArgumentDialog

APP = QApplication.instance() or QApplication([])


def test_dialog_title_has_independent_rtl_and_ltr_digits():
    dialog = HeadingArgumentDialog("123 متن فارسی ۴۵۶")
    try:
        dialog.show()
        APP.processEvents()
        block = dialog.editor.document().firstBlock()
        assert block.blockFormat().layoutDirection() == Qt.RightToLeft
        line = block.layout().lineAt(0)
        for digits in ("123", "۴۵۶"):
            start = block.text().index(digits)
            assert line.cursorToX(start + 1)[0] < line.cursorToX(start + 2)[0]
        dialog.editor.setPlainText("English 123")
        assert dialog.editor.document().firstBlock().blockFormat().layoutDirection() == Qt.LeftToRight
    finally:
        dialog.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_title_only_replacement_and_undo():
    editor = QTextEdit()
    source = r"  \section[Short]{عنوان \textit{آزمایش}}\label{abc}"
    editor.setPlainText(source)
    controller = HeadingArgumentController(editor)
    try:
        cursor = editor.textCursor()
        assert controller.title_cursor(cursor).selectedText() == r"عنوان \textit{آزمایش}"
        def accept_title():
            dialog = APP.activeModalWidget()
            dialog.editor.setPlainText("عنوان ۱۲۳")
            dialog.accept()
        QTimer.singleShot(0, accept_title)
        assert controller.edit(cursor)
        assert editor.toPlainText() == r"  \section[Short]{عنوان ۱۲۳}\label{abc}"
        editor.undo()
        assert editor.toPlainText() == source
    finally:
        editor.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
