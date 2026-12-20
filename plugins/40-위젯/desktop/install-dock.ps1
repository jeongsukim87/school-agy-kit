# Install the optional desktop dock and a single launcher.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$WorkRoot, [switch]$Start, [switch]$AutoStart)
$ErrorActionPreference='Stop'
$root=(Resolve-Path -LiteralPath $WorkRoot).Path
$python=Join-Path $root '.venv\Scripts\pythonw.exe'
if (!(Test-Path -LiteralPath $python -PathType Leaf)) { throw '키트 가상환경이 있는 작업 폴더를 선택해 주세요.' }
$dir=Join-Path $env:LOCALAPPDATA 'SchoolWidgetLauncher'
[void][IO.Directory]::CreateDirectory($dir)
$entry=Join-Path $dir 'Start-Widgets.ps1'
$desktop=[Environment]::GetFolderPath('Desktop')
$link=Join-Path $desktop '위젯 모두 켜기.lnk'
$sc=(New-Object -ComObject WScript.Shell).CreateShortcut($link)
if ((Test-Path -LiteralPath $link) -and !$sc.Arguments.Contains($entry)) { throw '바탕화면에 같은 이름의 다른 바로가기가 있습니다.' }
foreach ($name in @('Start-Widgets.ps1','client.py','dock.pyw')) {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot $name) -Destination (Join-Path $dir $name) -Force
}
[IO.File]::WriteAllText((Join-Path $dir 'root.txt'),$root)
$sc.TargetPath="$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
$sc.Arguments='-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File "'+$entry+'"'
$sc.WorkingDirectory=$dir
$sc.WindowStyle=7
$sc.Description='설치된 위젯과 접힌 버튼 정렬판을 켭니다.'
$sc.IconLocation="$env:SystemRoot\System32\imageres.dll,109"
$sc.Save()
if ($AutoStart) {
    $folder=[Environment]::GetFolderPath('Startup')
    $login=Join-Path $folder '위젯 정렬판.lnk'
    $shell=New-Object -ComObject WScript.Shell
    $item=$shell.CreateShortcut($login)
    $argsLogin=$sc.Arguments+' -Only restore'
    if ((Test-Path -LiteralPath $login) -and ($item.TargetPath -ne $sc.TargetPath -or $item.Arguments -ne $argsLogin)) {
        throw '시작프로그램에 같은 이름의 다른 바로가기가 있습니다.'
    }
    & $entry -Only snapshot
    $state=Join-Path $dir 'startup.json'
    if (!(Test-Path -LiteralPath $state) -or (([IO.File]::ReadAllText($state) | ConvertFrom-Json).checked -isnot [array])) {
        throw '위젯 선택을 확인할 수 없습니다.'
    }
    $item.TargetPath=$sc.TargetPath
    $item.Arguments=$argsLogin
    $item.WorkingDirectory=$dir
    $item.WindowStyle=7
    $item.Save()
    $scripts=@('시간표위젯.pyw','바로가기위젯.pyw','달력위젯.pyw','kit_calendar.pyw') | ForEach-Object { Join-Path $root "widget\$_" }
    $usageScripts=@("$env:LOCALAPPDATA\school-usage-widget\usage\start.vbs","$HOME\claude-usage-widget\usage-widget-start.vbs")
    $backup=Join-Path $dir ("startup-backup-"+(Get-Date -Format yyyyMMdd-HHmmssfff))
    foreach ($file in Get-ChildItem -LiteralPath $folder -Filter '*.lnk' -File) {
        $old=$shell.CreateShortcut($file.FullName)
        $scriptPath=$old.Arguments.Trim().Trim('"')
        if (($old.TargetPath -eq $python -and $scriptPath -in $scripts) -or
            ($old.TargetPath -eq "$env:SystemRoot\System32\wscript.exe" -and $scriptPath -in $usageScripts)) {
            [void][IO.Directory]::CreateDirectory($backup)
            Move-Item -LiteralPath $file.FullName -Destination $backup
        }
    }
}
if ($Start) { Start-Process -FilePath $link -WindowStyle Hidden }
