# Install the optional desktop dock and a single launcher.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$WorkRoot, [switch]$Start)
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
foreach ($name in @('Start-Widgets.ps1','dock.pyw')) {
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
if ($Start) { Start-Process -FilePath $link -WindowStyle Hidden }
