# Copyright 2026 ETH Zurich and University of Bologna.
# Solderpad Hardware License, Version 0.51, see LICENSE for details.
# SPDX-License-Identifier: SHL-0.51

# The targets of pulp-formal.mk, for use in this repository, with everything built in build/.

all: pulp_formal_test pulp_formal_docs

include pulp-formal.mk

.PHONY: all
