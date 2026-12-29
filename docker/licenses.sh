#!/usr/bin/env bash
# Copyright 2026 ETH Zurich and University of Bologna.
# Licensed under the Apache License, Version 2.0, see LICENSE for details.
# SPDX-License-Identifier: Apache-2.0

# Collects the license texts of the tools listed in a file such as sources.txt, from their sources
# and those of their submodules, in a directory for each tool.
#
#     licenses.sh <list> <output directory>

set -euo pipefail

list=$(realpath "$1")
mkdir -p "$2"
out=$(realpath "$2")

grep -v '^#' "$list" | while read -r tool _ url revision; do
  src=$(mktemp -d)
  cd "$src"
  git init -q
  git remote add origin "$url"
  git fetch -q --depth 1 origin "$revision"
  git -c advice.detachedHead=false checkout -q FETCH_HEAD
  git submodule -q update --init --recursive --depth 1
  mkdir "$out/$tool"
  find . -type f \( -iname 'licen[sc]e*' -o -iname 'copying*' -o -iname 'copyright*' \
      -o -iname 'notice*' -o -path '*/LICENSES/*' \) \
    -not -path '*/.git/*' -not -path '*/test/*' -not -path '*/tests/*' -not -path '*/docs/*' \
    -exec cp --parents -t "$out/$tool" {} +
  cd /
  rm -rf "$src"
done
cp "$list" "$out/"
