<#
Shuts pve1..pve3 down cleanly (ACPI power button, like pressing the power key),
so Proxmox stops its containers before powering off.
#>
$vbox = 'C:\Program Files\Oracle\VirtualBox\VBoxManage.exe'
$running = (& $vbox list runningvms) -join "`n"
foreach ($node in @('pve3', 'pve2', 'pve1')) {
    if ($running -match "`"$node`"") {
        Write-Host "Desligando $node..."
        & $vbox controlvm $node acpipowerbutton | Out-Null
    }
}
Write-Host 'Sinal de desligar enviado. As VMs levam até 1 minuto para parar.'
