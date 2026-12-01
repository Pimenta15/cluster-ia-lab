#!/bin/bash
# Prepares the Ansible control node inside WSL (Ubuntu 22.04 or newer), once:
#   - ansible-core 2.18 in /opt/ansible-venv (the distro's Ansible is too old for Debian 13 targets),
#   - an SSH key for root access to the nodes and containers,
#   - ../segredos/authorized_keys, which the unattended installer puts on every node.
# Usage, from the repository root in PowerShell:  wsl -d Ubuntu-22.04 -- ./ansible/preparar-wsl.sh
set -euo pipefail
cd "$(dirname "$0")"

SUDO=""
[ "$(id -u)" -eq 0 ] || SUDO="sudo"

echo "== Python 3.11 e ansible-core 2.18 em /opt/ansible-venv"
$SUDO apt-get update -qq
$SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3.11 python3.11-venv openssh-client >/dev/null
if [ ! -x /opt/ansible-venv/bin/ansible-playbook ]; then
  $SUDO python3.11 -m venv /opt/ansible-venv
  $SUDO /opt/ansible-venv/bin/pip install -q --upgrade pip
  $SUDO /opt/ansible-venv/bin/pip install -q "ansible-core>=2.18,<2.19"
fi
/opt/ansible-venv/bin/ansible-playbook --version | head -1

echo "== Chave SSH do Ansible"
if [ ! -f ~/.ssh/id_ed25519 ]; then
  mkdir -p ~/.ssh
  ssh-keygen -q -t ed25519 -N "" -C "ansible@cluster-ia-lab" -f ~/.ssh/id_ed25519
fi
public_key="$(cat ~/.ssh/id_ed25519.pub)"

mkdir -p ../segredos
touch ../segredos/authorized_keys
grep -qxF "$public_key" ../segredos/authorized_keys || echo "$public_key" >> ../segredos/authorized_keys
echo "Chave pública registrada em segredos/authorized_keys:"
echo "  $public_key"

echo "== Pronto. Próximo passo: definir a senha do root (README, passo 3)."
