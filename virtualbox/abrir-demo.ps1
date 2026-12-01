<#
Prepares the live demo: starts the three Proxmox VMs (headless) if needed, waits until the
cluster panel, the pipeline API and Grafana answer, then opens the four demo tabs.
Usage:
  powershell -ExecutionPolicy Bypass -File .\virtualbox\abrir-demo.ps1 [-SemAbrir]
-SemAbrir only checks everything, without opening the browser.
#>
param([switch]$SemAbrir)

$vbox = 'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe'
$nodes = @('pve1', 'pve2', 'pve3')
$tabs = [ordered]@{
    'Proxmox'  = 'https://192.168.56.11:8006'
    'Pipeline' = 'http://192.168.56.23:8000'
    'RabbitMQ' = 'http://192.168.56.22:15672'
    'Grafana'  = 'http://192.168.56.27:3000'
}

function Test-Port([string]$ip, [int]$port) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $async = $client.BeginConnect($ip, $port, $null, $null)
        return ($async.AsyncWaitHandle.WaitOne(2000) -and $client.Connected)
    } catch { return $false } finally { $client.Close() }
}

function Test-Http([string]$url) {
    try {
        $response = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 5
        return $response.StatusCode -eq 200
    } catch { return $false }
}

function Wait-Until([string]$label, [scriptblock]$check, [int]$minutes) {
    $deadline = (Get-Date).AddMinutes($minutes)
    while ((Get-Date) -lt $deadline) {
        if (& $check) { Write-Host "  ok: $label"; return $true }
        Start-Sleep -Seconds 5
    }
    Write-Host "  NÃO respondeu em $minutes min: $label"
    return $false
}

Write-Host 'VMs do cluster:'
$running = (& $vbox list runningvms) -join "`n"
foreach ($node in $nodes) {
    if ($running -match "`"$node`"") {
        Write-Host "  $node já está ligada"
    } else {
        Write-Host "  ligando $node em segundo plano..."
        & $vbox startvm $node --type headless | Out-Null
    }
}

Write-Host 'Esperando os serviços:'
$panel = Wait-Until 'painel do Proxmox (192.168.56.11:8006)' { Test-Port '192.168.56.11' 8006 } 6
$api = Wait-Until 'API do pipeline, banco e fila' { Test-Http 'http://192.168.56.23:8000/api/health' } 6
$grafana = Wait-Until 'Grafana' { Test-Http 'http://192.168.56.27:3000/api/health' } 4

if ($SemAbrir) {
    Write-Host 'Conferência feita (sem abrir o navegador).'
} else {
    foreach ($name in $tabs.Keys) { Start-Process $tabs[$name] }
    Write-Host 'Abas abertas: Proxmox, Pipeline, RabbitMQ e Grafana.'
    Write-Host 'Proxmox: root / Linux PAM. RabbitMQ: admin (senha em segredos\rabbitmq_admin_password).'
}
if (-not ($panel -and $api -and $grafana)) { exit 1 }
