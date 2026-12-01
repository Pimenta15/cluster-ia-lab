<#
Starts pve1..pve3 in the background (no VirtualBox window) and opens the
Proxmox admin panel in the default Windows browser once it answers.
#>
$ErrorActionPreference = 'Stop'
$vbox = 'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe'
$nodes = @('pve1', 'pve2', 'pve3')
$panelUrl = 'https://192.168.56.11:8006'

$running = (& $vbox list runningvms) -join "`n"
foreach ($node in $nodes) {
    if ($running -match "`"$node`"") {
        Write-Host "$node já está ligada."
    } else {
        Write-Host "Ligando $node em segundo plano..."
        & $vbox startvm $node --type headless | Out-Null
    }
}

Write-Host "Esperando o painel responder em $panelUrl ..."
for ($attempt = 0; $attempt -lt 60; $attempt++) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $client.Connect('192.168.56.11', 8006)
        $client.Close()
        Start-Process $panelUrl
        Write-Host 'Painel no ar. O navegador vai avisar do certificado autoassinado: clique em Avançado e prossiga.'
        exit 0
    } catch {
        Start-Sleep -Seconds 5
    } finally {
        $client.Dispose()
    }
}
Write-Host 'O painel não respondeu em 5 minutos. Veja a tela da pve1 no VirtualBox.'
exit 1
