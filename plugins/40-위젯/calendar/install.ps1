# Windows PowerShell 5.1. 선택한 경우에만 실행한다.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$WorkRoot,
    [switch]$Start
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath $WorkRoot).Path
$python = Join-Path $root '.venv\Scripts\python.exe'
$pythonw = Join-Path $root '.venv\Scripts\pythonw.exe'
$folder = Join-Path $root 'widget'
$source = Join-Path $PSScriptRoot 'calendar.pyw'
$dest = Join-Path $folder 'kit_calendar.pyw'
foreach ($path in @($python,$pythonw,$source,(Join-Path $root 'teacher_config.py'))) {
    if (!(Test-Path -LiteralPath $path -PathType Leaf)) { throw '키트 작업 폴더와 가상환경 준비 상태를 확인하세요.' }
}
& $python -I -B -c "import tkinter, PIL.Image, google.oauth2.credentials, google.auth.transport.requests, googleapiclient.discovery"
if ($LASTEXITCODE) { throw '키트 가상환경에 Pillow, google-auth, requests, google-api-python-client가 필요합니다.' }
if (!(Test-Path -LiteralPath $folder -PathType Container)) { throw '키트의 widget 폴더를 찾지 못했습니다.' }
$exists = Test-Path -LiteralPath $dest -PathType Leaf
$same = $false
if ($exists) {
    $body = [IO.File]::ReadAllText($dest)
    $withoutLoader = $body -replace '(?ms)^# school-widget-loader-v1\r?\n.*?^# end-school-widget-loader\s*',''
    $same = $withoutLoader.Trim() -ceq [IO.File]::ReadAllText($source).Trim()
}
if ($same) {
    Write-Output '최신 캘린더 위젯이 이미 설치되어 있습니다.'
} else {
    if ($exists) {
        $backup = "$dest.$([guid]::NewGuid().ToString('N')).bak"
        if (!(Select-String -LiteralPath $dest -SimpleMatch 'school-kit-calendar-v1' -Quiet -Encoding UTF8)) {
            throw '같은 이름의 다른 파일이 있습니다. 덮어쓰지 않았습니다.'
        }
        [IO.File]::Replace((Copy-Item -LiteralPath $source -Destination "$backup.tmp" -PassThru).FullName, $dest, $backup)
    } else {
        [IO.File]::Copy($source, $dest, $false)
    }
    Write-Output '구글 캘린더 위젯을 설치했습니다.'
}
& (Join-Path (Split-Path $PSScriptRoot) 'desktop\enable.ps1') -Kind calendar -Entry $dest
if ($Start) {
    Start-Process -FilePath $pythonw -ArgumentList ('"'+$dest+'"') -WorkingDirectory $root -WindowStyle Hidden
}
