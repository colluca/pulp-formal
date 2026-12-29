# syntax=docker/dockerfile:1
# Copyright 2026 ETH Zurich and University of Bologna.
# Licensed under the Apache License, Version 2.0, see LICENSE for details.
# SPDX-License-Identifier: Apache-2.0

# An image with pulp-formal, ready to prove IPs with the yosys and svlean backends. It has:
# - Yosys with the slang plugin, SymbiYosys, Yices and Bender, copied from IIC-OSIC-TOOLS
#   (https://github.com/iic-jku/iic-osic-tools);
# - pulp-formal and SVLean, installed from their lockfiles;
# - the pinned Lean toolchain, with SVLean's Lean package (SVLean.Core and ASIClib) already built.
# It has no Jasper, so the jasper backend does not run in it.
#
# CI publishes it as ghcr.io/colluca/pulp-formal. To build it instead, from the root of this
# repository:
#
#     docker build -t pulp-formal .
#
# SVLean comes from its repository, at the revision in SVLEAN_GIT: update it there to use a newer
# one. To build with a local copy of SVLean instead, give its directory as the svlean build
# context:
#
#     docker build -t pulp-formal --build-context svlean=../svlean .
#
# Run it on the current directory. With --user, the files it writes there belong to you:
#
#     docker run --rm -it --user "$(id -u):$(id -g)" -v "$PWD:/work" pulp-formal

# IIC-OSIC-TOOLS, a monthly release pinned by its digest. It is large, with PDKs and tools for
# the whole design flow, so what the image needs from it is gathered in /opt/yosys and
# /opt/bin, and only that is copied. -L copies the slang plugin itself, instead of a link. The other
# plugins of Yosys are left out. A new release needs new revisions in docker/sources.txt.
FROM hpretl/iic-osic-tools:2026.12@sha256:2a21dd4f866df8b10a2ec1754348306339087e0315be6b7915a699a2aa869c19 AS iic-osic-tools
USER root
RUN mkdir -p /opt/yosys/bin /opt/yosys/share /opt/bin \
 && cd /foss/tools/yosys/bin \
 && cp yosys yosys-abc yosys-smtbmc yosys-witness sby yices yices-smt2 /opt/yosys/bin/ \
 && cp -rL /foss/tools/yosys/share/yosys /opt/yosys/share/ \
 && find /opt/yosys/share/yosys/plugins -type f ! -name slang.so -delete \
 && cp -L /foss/tools/bin/bender /foss/tools/bin/uv /opt/bin/

# The sources of SVLean, at the root of this stage, as in a local copy given with
# --build-context, which replaces this stage.
FROM scratch AS svlean
ARG SVLEAN_GIT=https://github.com/colluca/svlean.git#409ccfc31d3c75b3f2cd50e480dc59d9fc82ae6a
ADD ${SVLEAN_GIT} /

# The license texts of the tools that the image has in binary form, and where to find their sources.
FROM ubuntu:24.04 AS licenses
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates git
COPY docker/licenses.sh docker/sources.txt /tmp/
RUN /tmp/licenses.sh /tmp/sources.txt /opt/licenses

# The Ubuntu release of IIC-OSIC-TOOLS, whose libraries its tools are linked to.
FROM ubuntu:24.04

LABEL org.opencontainers.image.source=https://github.com/colluca/pulp-formal \
      org.opencontainers.image.description="pulp-formal, with its yosys and svlean backends"

ARG ELAN_VERSION=4.5.0

# Lake needs git to fetch ASIClib. make is for the Makefiles of the projects run in the image.
# SymbiYosys needs Python with click, and Yosys the libraries.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl git make \
      python3 python3-click \
      libffi8 libgmp10 libpython3.12t64 libreadline8t64 libtcl8.6 libtomlplusplus3t64 zlib1g \
 && rm -rf /var/lib/apt/lists/*

# Yosys finds its share directory, and SymbiYosys its Python modules, relative to bin.
COPY --from=iic-osic-tools /opt/yosys /opt/yosys
COPY --from=iic-osic-tools /opt/bin /usr/local/bin
ENV PATH=/opt/yosys/bin:$PATH

# elan, with the Lean toolchain of SVLean's Lean package as its default. Everything is
# installed under /opt, so any user the container runs as can read it.
ENV ELAN_HOME=/opt/elan \
    PATH=/opt/elan/bin:$PATH
COPY --from=svlean lean/lean-toolchain /tmp/lean-toolchain
RUN curl -sSfL "https://github.com/leanprover/elan/releases/download/v${ELAN_VERSION}/elan-$(uname -m)-unknown-linux-gnu.tar.gz" \
      | tar -xz -C /tmp \
 && /tmp/elan-init -y --no-modify-path --default-toolchain "$(cat /tmp/lean-toolchain)" \
 && rm /tmp/elan-init /tmp/lean-toolchain

# SVLean's Lean package, built here once. pulp-formal checks proofs against these compiled
# modules, and cannot build them itself when the container runs as another user.
COPY --from=svlean lean /opt/svlean/lean
RUN cd /opt/svlean/lean && lake build

# Each tool in its own environment with the dependencies of its lockfile, without the test and
# docs extras. The tools are installed in editable mode, as SVLean finds its Lean package next
# to its sources.
COPY --from=svlean pyproject.toml uv.lock README.md LICENSE /opt/svlean/
COPY --from=svlean src /opt/svlean/src
COPY pyproject.toml uv.lock README.md LICENSE /opt/pulp-formal/
COPY src /opt/pulp-formal/src
RUN for tool in svlean pulp-formal; do \
      UV_PROJECT_ENVIRONMENT="/opt/venvs/$tool" uv sync --project "/opt/$tool" --locked \
        --no-default-groups --no-cache --python 3.12 \
      && ln -s "/opt/venvs/$tool/bin/$tool" /usr/local/bin/; \
    done

# git refuses a repository that belongs to another user. The one mounted at /work can appear to,
# depending on how Docker shares the host's files.
RUN git config --system --add safe.directory '*'

COPY --from=licenses /opt/licenses /opt/licenses

WORKDIR /work
CMD ["bash"]
