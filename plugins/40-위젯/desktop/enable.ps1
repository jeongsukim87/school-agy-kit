# Install only the desktop UI layer. No user settings or account files are copied.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][ValidateSet('shortcut','calendar','lesson')][string]$Kind,
    [Parameter(Mandatory=$true)][string]$Entry
)
$ErrorActionPreference = 'Stop'
$path = (Resolve-Path -LiteralPath $Entry).Path
if ([IO.Path]::GetExtension($path) -ne '.pyw') { throw '위젯 .pyw 파일이 필요합니다.' }
$utf8 = [Text.UTF8Encoding]::new($false,$true)
$source = [IO.File]::ReadAllText($path,$utf8)
$marker = 'if __name__ == "__main__":'
$index = $source.LastIndexOf($marker, [StringComparison]::Ordinal)
$requires = @{
    lesson=@('class Widget:', 'def pick_theme(', 'def grip_start(', 'def open_window(')
    shortcut=@('class Widget:', 'def set_bar_percent(', 'def build_chip(', 'def bind_move(')
    calendar=@('class Widget:', 'def toggle_fold(', 'def change_background(', 'def size_dialog(')
}
foreach ($term in $requires[$Kind]) {
    if ($index -lt 0 -or !$source.Contains($term)) { throw '지원하지 않는 위젯 버전입니다. 원본을 유지합니다.' }
}
$folder = Join-Path (Join-Path $env:LOCALAPPDATA 'SchoolWidgetUpdates') $Kind
$active = Join-Path $folder 'active'
[void][IO.Directory]::CreateDirectory($folder)
$ticket = [guid]::NewGuid().ToString('N')
if (!(Test-Path -LiteralPath $active)) {
    $stage = Join-Path $folder "initial-$ticket"
    [void][IO.Directory]::CreateDirectory($stage)
    foreach ($name in @('client',$Kind)) {
        $target = if ($name -eq 'client') {'client.py'} else {'ui.py'}
        $code = [IO.File]::ReadAllText((Join-Path $PSScriptRoot "$name.py"),$utf8)
        [IO.File]::WriteAllText((Join-Path $stage $target),$code.Replace("`r`n","`n"),$utf8)
    }
    for ($attempt=0; $attempt -lt 8; $attempt++) {
        try { [IO.Directory]::Move($stage,$active); break }
        catch [IO.IOException] {
            if ($attempt -eq 7) { throw }
            Start-Sleep -Milliseconds 180
        }
    }
}
if (!$source.Contains('# school-widget-loader-v1')) {
    $loader = [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'loader.py'),$utf8).Replace('__KIND__',$Kind)
    $output = $source.Insert($index,$loader+"`n`n")
    $temp = Join-Path $folder "install-$ticket.pyw"
    $backup = Join-Path $folder "before-$ticket.pyw"
    [IO.File]::WriteAllText($temp,$output,$utf8)
    if ([IO.Path]::GetPathRoot($temp) -eq [IO.Path]::GetPathRoot($path)) {
        [IO.File]::Replace($temp,$path,$backup)
    } else {
        [IO.File]::Copy($path,$backup)
        [IO.File]::Copy($temp,$path,$true)
    }
}
Write-Verbose "위젯 업데이트 준비 완료 ($Kind)"
