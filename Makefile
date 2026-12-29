# Copyright 2026 ETH Zurich and University of Bologna.
# Licensed under the Apache License, Version 2.0, see LICENSE for details.
# SPDX-License-Identifier: Apache-2.0

# The targets of pulp-formal.mk, for use in this repository, with everything built in build/.

all: pulp_formal_test pulp_formal_docs

include pulp-formal.mk

.PHONY: all
