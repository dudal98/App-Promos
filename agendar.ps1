# Cria (ou atualiza) uma tarefa no Agendador de Tarefas do Windows que roda o aiqfome.py todo dia.
# Uso:  powershell -ExecutionPolicy Bypass -File agendar.ps1            (todo dia às 10:30)
#       powershell -ExecutionPolicy Bypass -File agendar.ps1 -Hora 17:00
# Para remover:  Unregister-ScheduledTask -TaskName "Promocoes aiqfome" -Confirm:$false
param([string]$Hora = "10:30")

$pasta  = $PSScriptRoot
$python = (Get-Command python -ErrorAction Stop).Source
$acao   = New-ScheduledTaskAction -Execute $python -Argument "`"$pasta\aiqfome.py`"" -WorkingDirectory $pasta
$quando = New-ScheduledTaskTrigger -Daily -At $Hora
# Se o PC estiver desligado no horário, roda assim que ligar.
$config = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 30)

Register-ScheduledTask -TaskName "Promocoes aiqfome" -Action $acao -Trigger $quando -Settings $config `
  -Description "Atualiza aiqfome.json/aiqfome.js com as promoções do dia" -Force | Out-Null
Write-Host "Tarefa 'Promocoes aiqfome' agendada para todo dia às $Hora."
