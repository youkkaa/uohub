# SPDX-License-Identifier: GPL-3.0-or-later
"""Message translation: the source text is English, translations live in i18n/*.ts."""
import os
from PySide6.QtCore import QCoreApplication, QLocale, QTranslator

HERE = os.path.dirname(os.path.abspath(__file__))


def translate(context, text):
    return QCoreApplication.translate(context, text)


def install_translation(app):
    """The language of the system; English when there is no translation."""
    translator = QTranslator(app)
    for folder in (os.path.join(HERE, "i18n"), os.path.join(HERE, "..", "i18n")):
        if translator.load(QLocale(), "uohub", "_", folder):
            app.installTranslator(translator)
            return
