# SPDX-License-Identifier: GPL-3.0-or-later
"""Message translation: the source text is English, translations live in i18n/*.ts."""
from PySide6.QtCore import QCoreApplication


def translate(context, text):
    return QCoreApplication.translate(context, text)
