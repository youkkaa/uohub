# SPDX-License-Identifier: GPL-3.0-or-later
VERSION = $(shell sed -n 's/^VERSION = "\(.*\)"/\1/p' src/version.py)
PREFIX ?= /usr
SYSCONFDIR ?= /etc
SHARE = $(PREFIX)/share/uohub
LRELEASE ?= $(firstword $(wildcard /usr/lib/qt6/bin/lrelease /usr/lib64/qt6/bin/lrelease) lrelease)
LUPDATE ?= $(firstword $(wildcard /usr/lib/qt6/bin/lupdate /usr/lib64/qt6/bin/lupdate) lupdate)
QM = $(patsubst %.ts,%.qm,$(wildcard i18n/*.ts))

all: $(QM)

%.qm: %.ts
	$(LRELEASE) -silent $< -qm $@

# collect new texts into the translation files
translations:
	$(LUPDATE) src/*.py src/qml/*.qml -locations none -source-language en -ts $(wildcard i18n/*.ts)

check:
	PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests

run: all
	python3 -B src/app.py

install: all
	install -d $(DESTDIR)$(SHARE)/qml $(DESTDIR)$(SHARE)/i18n
	install -m644 src/*.py $(DESTDIR)$(SHARE)/
	install -m644 src/qml/*.qml $(DESTDIR)$(SHARE)/qml/
	install -m644 src/qml/*.svg $(DESTDIR)$(SHARE)/qml/
	install -m644 $(QM) $(DESTDIR)$(SHARE)/i18n/
	install -Dm644 data/70-uohub.rules $(DESTDIR)$(PREFIX)/lib/udev/rules.d/70-uohub.rules
	install -Dm644 data/70-uohub.rules $(DESTDIR)$(SHARE)/70-uohub.rules
	install -Dm644 data/uohub.desktop $(DESTDIR)$(PREFIX)/share/applications/uohub.desktop
	install -Dm644 data/uohub.svg $(DESTDIR)$(PREFIX)/share/icons/hicolor/scalable/apps/uohub.svg
	install -Dm644 data/uohub-symbolic.svg $(DESTDIR)$(PREFIX)/share/icons/hicolor/symbolic/apps/uohub-symbolic.svg
	install -Dm644 data/uohub-tray.desktop $(DESTDIR)$(SYSCONFDIR)/xdg/autostart/uohub-tray.desktop
	install -Dm644 data/io.github.youkkaa.uohub.metainfo.xml $(DESTDIR)$(PREFIX)/share/metainfo/io.github.youkkaa.uohub.metainfo.xml
	install -Dm644 LICENSE $(DESTDIR)$(PREFIX)/share/licenses/uohub/LICENSE
	install -d $(DESTDIR)$(PREFIX)/bin $(DESTDIR)$(PREFIX)/lib/systemd/user
	sed 's|@SHARE@|$(SHARE)|' data/uohub-camera.service.in > $(DESTDIR)$(PREFIX)/lib/systemd/user/uohub-camera.service
	sed 's|@SHARE@|$(SHARE)|' data/uohub-mic.service.in > $(DESTDIR)$(PREFIX)/lib/systemd/user/uohub-mic.service
	sed 's|@SHARE@|$(SHARE)|' data/uohub.in > $(DESTDIR)$(PREFIX)/bin/uohub
	chmod 755 $(DESTDIR)$(PREFIX)/bin/uohub

# source archive for packaging/arch/PKGBUILD
dist:
	tar --owner=0 --group=0 --numeric-owner --transform 's|^|uohub-$(VERSION)/|' --exclude='*.qm' --exclude=__pycache__ --exclude=packaging/arch/build \
		-czf packaging/arch/uohub-$(VERSION).tar.gz Makefile LICENSE README.md data i18n src tests

.PHONY: all translations check run install dist
