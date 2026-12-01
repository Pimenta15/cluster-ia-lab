[global]
keyboard = "pt-br"
country = "br"
fqdn = "{{FQDN}}"
mailto = "root@lab.local"
timezone = "America/Recife"
root-password-hashed = "{{ROOT_HASH}}"
root-ssh-keys = [
{{SSH_KEYS}}
]
reboot-mode = "power-off"

[network]
source = "from-answer"
cidr = "{{CIDR}}"
gateway = "192.168.56.1"
dns = "1.1.1.1"
filter.ID_NET_NAME = "enp0s3"

[disk-setup]
filesystem = "ext4"
disk-list = ["sda"]
