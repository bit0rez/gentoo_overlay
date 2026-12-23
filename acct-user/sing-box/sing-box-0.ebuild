# Copyright 2026 Ilya Merkulov
# Distributed under the terms of the GNU General Public License v2

EAPI=8

inherit acct-user

DESCRIPTION="Service user for sing-box"
ACCT_USER_ID=-1
ACCT_USER_GROUPS=( sing-box )

acct-user_add_deps
