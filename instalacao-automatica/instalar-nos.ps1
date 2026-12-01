<#
Unattended install of Proxmox VE on pve1..pve3:
  1. builds one auto-install ISO per node (Docker image lab/pve-auto-iso),
  2. boots every VM from its ISO (headless) and waits for the installer to power it off,
  3. ejects the ISO, boots from disk and waits for each admin panel (:8006).
Needs segredos\root.hash (created by the user; the password itself never leaves their terminal).
#>
param(
    [string]$SourceIsoDir = (Join-Path $env:USERPROFILE 'Downloads'),
    [string]$OutputDir = (Join-Path $env:USERPROFILE 'Downloads\proxmox-auto'),
    [int]$InstallTimeoutMin = 60,
    [string[]]$Only,
    [switch]$Rebuild
)

$ErrorActionPreference = 'Stop'
$vbox = 'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe'
$projectDir = Split-Path -Parent $PSScriptRoot
$allNodes = [ordered]@{ pve1 = '192.168.56.11'; pve2 = '192.168.56.12'; pve3 = '192.168.56.13' }
$nodes = [ordered]@{}
foreach ($name in $allNodes.Keys) { if (-not $Only -or $Only -contains $name) { $nodes[$name] = $allNodes[$name] } }
$machineFolder = ((& $vbox list systemproperties) | Where-Object { $_ -match '^Default machine folder:' }) -replace '^Default machine folder:\s+', ''

function Get-VmState([string]$name) {
    $line = & $vbox showvminfo $name --machinereadable | Where-Object { $_ -match '^VMState=' }
    return ($line -replace '^VMState="(.*)"$', '$1')
}

function Test-Port([string]$ip, [int]$port) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $async = $client.BeginConnect($ip, $port, $null, $null)
        return ($async.AsyncWaitHandle.WaitOne(2000) -and $client.Connected)
    } catch { return $false } finally { $client.Close() }
}

if (-not (Test-Path (Join-Path $projectDir 'segredos\root.hash'))) {
    throw 'Falta segredos\root.hash. Rode antes o comando que define a senha do root.'
}

$missing = @($nodes.Keys | Where-Object { -not (Test-Path (Join-Path $OutputDir "proxmox-auto-$_.iso")) })
if ($Rebuild -or $missing.Count -gt 0) {
    docker image inspect lab/pve-auto-iso *> $null
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'Construindo a imagem Docker com o proxmox-auto-install-assistant...'
        docker build -t lab/pve-auto-iso $PSScriptRoot
        if ($LASTEXITCODE -ne 0) { throw 'Falha ao construir a imagem Docker (o Docker Desktop está aberto?).' }
    }
    Write-Host 'Gerando as ISOs de instalação automática...'
    New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null
    docker run --rm -v "${projectDir}:/work:ro" -v "${SourceIsoDir}:/iso:ro" -v "${OutputDir}:/out" `
        lab/pve-auto-iso /work/instalacao-automatica/gerar-isos.sh
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao gerar as ISOs.' }
}

foreach ($node in $nodes.Keys) {
    $state = Get-VmState $node
    if ($state -eq 'running') { throw "$node está ligada. Desligue antes de reinstalar." }
    if ($state -eq 'saved') { & $vbox discardstate $node | Out-Null }
    & $vbox storageattach $node --storagectl SATA --port 1 --device 0 --type dvddrive `
        --medium (Join-Path $OutputDir "proxmox-auto-$node.iso") | Out-Null
    & $vbox modifyvm $node --boot1=dvd --boot2=disk | Out-Null
    & $vbox startvm $node --type headless | Out-Null
    Write-Host "${node}: instalação iniciada."
}

$deadline = (Get-Date).AddMinutes($InstallTimeoutMin)
$pending = [System.Collections.ArrayList]@($nodes.Keys)
while ($pending.Count -gt 0) {
    if ((Get-Date) -gt $deadline) {
        foreach ($node in $pending) {
            & $vbox controlvm $node screenshotpng (Join-Path $OutputDir "erro-$node.png") | Out-Null
        }
        throw "Instalação não terminou em $InstallTimeoutMin min: $($pending -join ', '). Telas salvas em $OutputDir."
    }
    Start-Sleep -Seconds 20
    foreach ($node in @($pending)) {
        if ((Get-VmState $node) -eq 'poweroff') {
            $diskGb = (Get-Item (Join-Path $machineFolder "$node\$node.vdi")).Length / 1GB
            if ($diskGb -lt 1) { throw "$node desligou sem instalar (disco com $([math]::Round($diskGb,2)) GB)." }
            Write-Host "${node}: instalação concluída ($(Get-Date -Format HH:mm), disco $([math]::Round($diskGb,1)) GB)."
            $pending.Remove($node)
        }
    }
}

foreach ($node in $nodes.Keys) {
    & $vbox storageattach $node --storagectl SATA --port 1 --device 0 --type dvddrive --medium emptydrive | Out-Null
    & $vbox modifyvm $node --boot1=disk --boot2=dvd | Out-Null
    & $vbox startvm $node --type headless | Out-Null
}

$deadline = (Get-Date).AddMinutes(15)
$waiting = [System.Collections.ArrayList]@($nodes.Keys)
while ($waiting.Count -gt 0 -and (Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 10
    foreach ($node in @($waiting)) {
        if (Test-Port $nodes[$node] 8006) {
            Write-Host "${node}: painel no ar em https://$($nodes[$node]):8006"
            $waiting.Remove($node)
        }
    }
}
if ($waiting.Count -gt 0) { throw "Painel não respondeu: $($waiting -join ', ')" }
Write-Host 'Os 3 nós estão instalados e no ar.'
