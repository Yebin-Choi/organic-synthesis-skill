# EPI Suite 설치. 관리자 권한이 필요한 두 단계를 한 번에 한다.
#   1) .NET Framework 3.5 켜기  (EPI Suite 의 보조 도구가 .NET 2.0 을 본다)
#   2) epiwebsetup.msi 설치
# 실행하면 관리자 권한 창이 한 번 뜬다. "예" 를 누르면 된다.

$ErrorActionPreference = 'Stop'
$msi = 'C:\Users\User\DSWU\synthesis\tools\episuite\payload\epiwebsetup.msi'

$me = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $me.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Host '관리자 권한으로 다시 띄웁니다. 창이 뜨면 "예" 를 누르세요.' -ForegroundColor Yellow
    Start-Process powershell.exe -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File',$PSCommandPath -Verb RunAs -Wait
    Write-Host '끝났습니다. 이 창은 닫아도 됩니다.' -ForegroundColor Green
    return
}

Write-Host '[1/2] .NET Framework 3.5 켜는 중 (윈도우 업데이트에서 받아오므로 몇 분 걸립니다)' -ForegroundColor Cyan
$f = Get-WindowsOptionalFeature -Online -FeatureName NetFx3
if ($f.State -eq 'Enabled') {
    Write-Host '      이미 켜져 있습니다.'
} else {
    Enable-WindowsOptionalFeature -Online -FeatureName NetFx3 -All -NoRestart | Out-Null
    Write-Host '      켰습니다.'
}

Write-Host '[2/2] EPI Suite 설치 중' -ForegroundColor Cyan
$log = 'C:\Users\User\DSWU\synthesis\tools\episuite\install.log'
$p = Start-Process msiexec.exe -ArgumentList "/i `"$msi`" /qb /norestart /l*v `"$log`"" -Wait -PassThru
Write-Host "      msiexec 종료 코드: $($p.ExitCode)"

if ($p.ExitCode -eq 0) {
    Write-Host '설치 성공.' -ForegroundColor Green
} else {
    Write-Host "설치 실패. 로그: $log" -ForegroundColor Red
}
Write-Host ''
Read-Host '엔터를 누르면 닫힙니다'
