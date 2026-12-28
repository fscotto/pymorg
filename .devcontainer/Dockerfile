FROM docker.io/library/node:22-bookworm-slim AS node
FROM registry.fedoraproject.org/fedora:45
USER root
RUN dnf -y --setopt=install_weak_deps=False install \
    bash-completion ca-certificates curl fzf git git-delta git-lfs gnupg2 less openssh-clients procps-ng ripgrep sudo zoxide python3 python3-pip python-unversioned-command binutils \
    && dnf clean all
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules/npm/ /usr/local/lib/node_modules/npm/
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
    && node --version && npm --version
RUN useradd --create-home --shell /bin/bash vscode \
    && echo 'vscode ALL=(ALL) NOPASSWD:ALL' > /etc/sudoers.d/vscode \
    && chmod 0440 /etc/sudoers.d/vscode
RUN usermod --home '/home/fscotto' --move-home vscode
ENV HOME="/home/fscotto"
RUN python3 -m venv /opt/python-tools \
    && /opt/python-tools/bin/pip install --no-cache-dir uv ruff ty \
    && ln -s /opt/python-tools/bin/uv /opt/python-tools/bin/ruff /opt/python-tools/bin/ty /usr/local/bin/
# Project dependencies, installed in the system Python (no virtualenv)
COPY requirements.txt /tmp/requirements.txt
RUN python3 -m pip install --no-cache-dir --only-binary :all: -r /tmp/requirements.txt pyinstaller \
    && rm /tmp/requirements.txt
USER vscode
RUN git config --global include.path /run/host-gitconfig
