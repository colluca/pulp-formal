# Copyright 2026 ETH Zurich and University of Bologna.
# Solderpad Hardware License, Version 0.51, see LICENSE for details.
# SPDX-License-Identifier: SHL-0.51

BENDER ?= bender

# The sources of the IP and its spec, as pulp-formal takes them with --flist.
build/formal.flist: Bender.yml
	mkdir -p build
	$(BENDER) script flist-plus -t formal > $@

.DELETE_ON_ERROR:
