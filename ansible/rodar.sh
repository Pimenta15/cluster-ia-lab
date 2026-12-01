#!/bin/bash
# Runs a playbook from WSL. Ansible ignores any ansible.cfg under /mnt/c (world-writable),
# so the settings are passed as environment variables here.
# Usage: ./rodar.sh playbooks/00-base.yml [extra ansible-playbook options]
set -euo pipefail
cd "$(dirname "$0")"
export ANSIBLE_INVENTORY="$PWD/inventory.yml"
export ANSIBLE_HOST_KEY_CHECKING=False
export ANSIBLE_RETRY_FILES_ENABLED=False
export ANSIBLE_CALLBACK_RESULT_FORMAT=yaml
export ANSIBLE_PIPELINING=True
export ANSIBLE_FORKS=3
export ANSIBLE_TIMEOUT=30
exec /opt/ansible-venv/bin/ansible-playbook "$@"
