# Copyright 2026 Ilya Merkulov
# Distributed under the terms of the GNU General Public License v2

EAPI=8

inherit shell-completion

DESCRIPTION="Universal proxy platform with SSH outbound support"
HOMEPAGE="https://sing-box.sagernet.org/"
SRC_URI="https://github.com/SagerNet/sing-box/releases/download/v${PV}/sing-box-${PV}-linux-amd64.tar.gz"
S="${WORKDIR}/sing-box-${PV}-linux-amd64"

LICENSE="GPL-3+"
SLOT="0"
KEYWORDS="-* amd64"
RESTRICT="strip"

DEPEND="acct-group/sing-box"
RDEPEND="
	${DEPEND}
	acct-user/sing-box
	sys-apps/util-linux[caps]
	sys-libs/glibc
	!net-proxy/sing-box
"

QA_PREBUILT="usr/bin/sing-box"

src_compile() {
	local shell
	for shell in bash zsh fish; do
		./sing-box completion "${shell}" > "${T}/${shell}" || die
	done
}

src_install() {
	dobin sing-box

	newinitd "${FILESDIR}/sing-box-r1.initd" sing-box
	newconfd "${FILESDIR}/sing-box.confd" sing-box
	insinto /etc/sing-box
	insopts -m 0640 -g sing-box
	doins "${FILESDIR}/config.json"

	newbashcomp "${T}/bash" sing-box
	newzshcomp "${T}/zsh" _sing-box
	newfishcomp "${T}/fish" sing-box.fish
}

pkg_postinst() {
	elog "OpenRC runs as sing-box. Before restarting, make existing config"
	elog "and SSH private key files readable by sing-box (root:sing-box 0640)."
	elog "Configure the SSH server, user, host key and authentication in"
	elog "/etc/sing-box/config.json before starting the sing-box service."
	elog "TUN requires /dev/net/tun. Automatic routing is disabled by default."
}
