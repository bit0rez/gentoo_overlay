# Copyright 2026 Ilya Merkulov
# Distributed under the terms of the GNU General Public License v2

EAPI=8

inherit desktop wrapper xdg

DESCRIPTION="Holst desktop client for collaborative online whiteboards"
HOMEPAGE="https://holst.so/"
APPIMAGE="Holst-${PV}.AppImage"
SRC_URI="https://storage.yandexcloud.net/holst-desktop-application/linux/${APPIMAGE}"
S="${WORKDIR}/squashfs-root"

LICENSE="all-rights-reserved"
SLOT="0"
KEYWORDS="amd64"
RESTRICT="bindist mirror strip"

BDEPEND="sys-fs/squashfs-tools"
RDEPEND="
	app-accessibility/at-spi2-core
	app-crypt/libsecret
	dev-libs/expat
	dev-libs/glib:2
	dev-libs/nspr
	dev-libs/nss
	media-libs/alsa-lib
	media-libs/libglvnd
	media-libs/mesa
	net-print/cups
	sys-apps/dbus
	virtual/libudev
	virtual/zlib
	x11-libs/cairo
	x11-libs/gtk+:3
	x11-libs/libdrm
	x11-libs/libX11
	x11-libs/libxcb
	x11-libs/libXcomposite
	x11-libs/libXdamage
	x11-libs/libXext
	x11-libs/libXfixes
	x11-libs/libxkbcommon
	x11-libs/libXrandr
	x11-libs/pango
	x11-misc/xdg-utils
"

QA_PREBUILT="opt/holst/*"

src_unpack() {
	# Both releases have a 188392-byte AppImage runtime before SquashFS.
	unsquashfs -no-progress -offset 188392 "${DISTDIR}/${APPIMAGE}" || die
}

src_prepare() {
	default
	sed -i 's|^Exec=.*|Exec=holst %U|' holst-desktop-app.desktop || die
}

src_install() {
	domenu holst-desktop-app.desktop
	insinto /usr/share/icons
	doins -r usr/share/icons/hicolor

	insinto /opt/holst
	doins -r locales resources usr/lib
	doins *.pak *.bin *.dat *.so* *.json LICENSE*
	exeinto /opt/holst
	doexe holst-desktop-app chrome_crashpad_handler chrome-sandbox
	make_wrapper holst /opt/holst/holst-desktop-app "" /opt/holst:/opt/holst/lib
}
