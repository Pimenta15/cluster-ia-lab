#!/bin/bash
# Builds one unattended Proxmox VE ISO per node.
# Runs inside the lab/pve-auto-iso container with:
#   /iso   -> folder with the original Proxmox ISO (read-only)
#   /work  -> this folder (templates) plus ../segredos (root password hash, public keys)
#   /out   -> where the per-node ISOs are written
set -euo pipefail

# Newest proxmox-ve_*.iso in the folder, unless PVE_ISO names one (tested with 9.3-1).
source_iso="${PVE_ISO:-$(ls -1 /iso/proxmox-ve_*.iso 2>/dev/null | sort -V | tail -1)}"
[ -f "$source_iso" ] || { echo "nenhuma proxmox-ve_*.iso encontrada em /iso" >&2; exit 1; }
echo "ISO de origem: $source_iso"
template="/work/instalacao-automatica/answer.toml.tpl"
hash_file="/work/segredos/root.hash"
keys_file="/work/segredos/authorized_keys"
validate_only="${1:-}"

[ -f "$hash_file" ] || { echo "falta $hash_file (hash da senha do root)" >&2; exit 1; }
root_hash="$(tr -d '\r\n' < "$hash_file")"
ssh_keys="$(grep -v '^\s*$' "$keys_file" | tr -d '\r' | sed 's/.*/  "&",/')"

mkdir -p /out /tmp/answers
declare -A nodes=([pve1]=11 [pve2]=12 [pve3]=13)
for node in pve1 pve2 pve3; do
  answer="/tmp/answers/answer-$node.toml"
  awk -v fqdn="$node.lab.local" -v cidr="192.168.56.${nodes[$node]}/24" \
      -v hash="$root_hash" -v keys="$ssh_keys" '
    { gsub(/\{\{FQDN\}\}/, fqdn); gsub(/\{\{CIDR\}\}/, cidr) }
    /\{\{ROOT_HASH\}\}/ { sub(/\{\{ROOT_HASH\}\}/, ""); sub(/""/, "\"" hash "\""); }
    /\{\{SSH_KEYS\}\}/ { print keys; next }
    { print }' "$template" > "$answer"
  proxmox-auto-install-assistant validate-answer "$answer"
  if [ "$validate_only" != "--validate-only" ]; then
    proxmox-auto-install-assistant prepare-iso "$source_iso" \
      --fetch-from iso --answer-file "$answer" --tmp /out --output "/out/proxmox-auto-$node.iso"
  fi
done
ls -lh /out
