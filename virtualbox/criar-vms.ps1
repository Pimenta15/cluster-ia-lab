<#
Creates the three Proxmox VE nodes (pve1, pve2, pve3) in VirtualBox.
Usage:
  .\criar-vms.ps1 -IsoPath $env:USERPROFILE\Downloads\proxmox-ve_9.3-1.iso [-MemoryMb 24576] [-Cpus 4]
Safe to run again: VMs that already exist are skipped, nothing is deleted.
#>
param(
    [Parameter(Mandatory = $true)][string]$IsoPath,
    [int]$MemoryMb = 24576,
    [int]$Cpus = 4,
    [int]$DiskGb = 64,
    [string]$HostOnlyIp = '192.168.56.1',
    [switch]$Start
)

$ErrorActionPreference = 'Stop'
$vbox = 'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe'
$nodes = @('pve1', 'pve2', 'pve3')

if (-not (Test-Path $vbox)) { throw 'VBoxManage não encontrado. Instale o VirtualBox primeiro.' }
if (-not (Test-Path $IsoPath)) { throw "ISO não encontrada: $IsoPath" }
$IsoPath = (Resolve-Path $IsoPath).Path

function Invoke-VBox {
    & $vbox @args
    if ($LASTEXITCODE -ne 0) { throw "VBoxManage $($args -join ' ') falhou (código $LASTEXITCODE)" }
}

function Get-HostOnlyAdapter([string]$ip) {
    $name = $null
    foreach ($line in (& $vbox list hostonlyifs)) {
        if ($line -match '^Name:\s+(.+)$') { $name = $Matches[1].Trim() }
        elseif ($line -match '^IPAddress:\s+(.+)$' -and $Matches[1].Trim() -eq $ip) { return $name }
    }
    return $null
}

function Test-VmExists([string]$name) {
    foreach ($line in (& $vbox list vms)) {
        if ($line -match '^"(.+)"\s') { if ($Matches[1] -eq $name) { return $true } }
    }
    return $false
}

$adapter = Get-HostOnlyAdapter $HostOnlyIp
if (-not $adapter) {
    Write-Host "Nenhum adaptador host-only com IP $HostOnlyIp; criando um..."
    $created = (& $vbox hostonlyif create) -join "`n"
    if ($created -notmatch "Interface '(.+)' was successfully created") { throw "Falha ao criar o adaptador host-only:`n$created" }
    $adapter = $Matches[1]
    Invoke-VBox hostonlyif ipconfig $adapter --ip $HostOnlyIp --netmask 255.255.255.0
}
Write-Host "Rede do laboratório: '$adapter' ($HostOnlyIp/24)"

$machineFolder = ((& $vbox list systemproperties) | Where-Object { $_ -match '^Default machine folder:' }) -replace '^Default machine folder:\s+', ''

foreach ($node in $nodes) {
    if (Test-VmExists $node) {
        Write-Host "$node já existe, mantida."
        continue
    }
    Write-Host "Criando $node ($MemoryMb MB, $Cpus vCPUs, disco de $DiskGb GB)..."
    Invoke-VBox createvm --name $node --ostype Debian_64 --register
    Invoke-VBox modifyvm $node `
        --memory=$MemoryMb --cpus=$Cpus --ioapic=on --paravirt-provider=kvm `
        --graphicscontroller=vmsvga --vram=16 --audio-enabled=off --rtc-use-utc=on `
        --boot1=disk --boot2=dvd --boot3=none --boot4=none `
        --nic1=hostonly --host-only-adapter1="$adapter" --nic-type1=virtio --nic-promisc1=allow-all `
        --nic2=nat --nic-type2=virtio

    $disk = Join-Path (Join-Path $machineFolder $node) "$node.vdi"
    Invoke-VBox createmedium disk --filename $disk --size ($DiskGb * 1024) --format VDI --variant Standard
    Invoke-VBox storagectl $node --name SATA --add sata --controller IntelAhci --portcount 2 --hostiocache on
    Invoke-VBox storageattach $node --storagectl SATA --port 0 --device 0 --type hdd --medium $disk --nonrotational on --discard on
    Invoke-VBox storageattach $node --storagectl SATA --port 1 --device 0 --type dvddrive --medium $IsoPath
}

Write-Host ''
Write-Host 'Valores para o instalador do Proxmox (rede: escolher a placa enp0s3):'
$i = 11
foreach ($node in $nodes) {
    Write-Host ("  {0}: hostname {0}.lab.local  IP 192.168.56.{1}/24  gateway {2}  DNS 1.1.1.1" -f $node, $i, $HostOnlyIp)
    $i++
}

if ($Start) {
    foreach ($node in $nodes) { Invoke-VBox startvm $node --type gui }
}
