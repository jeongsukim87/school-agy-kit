param([ValidateSet('restore','snapshot','all','widgets','lesson','usage','shortcut','calendar')][string]$Only='all')
$ErrorActionPreference = 'Stop'
$gate = New-Object System.Threading.Mutex($false,'Local\SchoolWidgetLauncher')
try {
    try { $entered = $gate.WaitOne(15000) } catch [System.Threading.AbandonedMutexException] { $entered = $true }
    if (!$entered) { return }
    $homeDir = [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'root.txt')).Trim()
    $calendar = Join-Path $homeDir 'widget\kit_calendar.pyw'
    if (!(Test-Path -LiteralPath $calendar)) { $calendar=Join-Path $homeDir 'widget\달력위젯.pyw' }
    $python = Join-Path $homeDir '.venv\Scripts\pythonw.exe'
    $usage = Join-Path $env:LOCALAPPDATA 'school-usage-widget\usage\widget.ps1'
    $titles = @{lesson='다음 수업';usage='AI 사용량';shortcut='바로가기';calendar='캘린더'}
    $apps = [ordered]@{
        '다음 수업' = Join-Path $homeDir 'widget\시간표위젯.pyw'
        '바로가기' = Join-Path $homeDir 'widget\바로가기위젯.pyw'
        '캘린더' = $calendar
        '정렬판' = Join-Path $PSScriptRoot 'dock.pyw'
        'AI 사용량' = $usage
    }
    function Get-WidgetCommands {
        Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' or Name='python.exe' or Name='powershell.exe' or Name='pwsh.exe'" |
            Where-Object { $_.SessionId -eq [Diagnostics.Process]::GetCurrentProcess().SessionId -and $_.ProcessId -ne $PID } |
            ForEach-Object { if ($_.CommandLine) { $_.CommandLine.Replace('/','\') } }
    }
    function Test-WidgetRunning($commands,$path) {
        $pattern = '(?:^|[\s"])'+[regex]::Escape($path)+'(?=["\s]|$)'
        return [bool]($commands -match $pattern)
    }
    $running = @(Get-WidgetCommands)
    $state = Join-Path $PSScriptRoot 'startup.json'
    if ($Only -eq 'snapshot') {
        if (!(Test-Path -LiteralPath $state)) {
            $active = @($titles.Keys | Where-Object { Test-WidgetRunning $running $apps[$titles[$_]] })
            [IO.File]::WriteAllText($state,(ConvertTo-Json -InputObject @{checked=$active} -Compress))
        }
        return
    }
    if ($Only -eq 'restore') {
        $selected = @('정렬판')
        try {
            $saved = ConvertFrom-Json -InputObject ([IO.File]::ReadAllText($state))
            if ($saved.checked -is [array]) {
                foreach ($key in $saved.checked) {
                    if ($key -is [string] -and $titles.ContainsKey($key)) { $selected += $titles[$key] }
                }
            }
        } catch { } # Keep dock available with missing or invalid settings.
    }
    $started = @()
    $errorsFound = @()
    foreach ($name in $apps.Keys) {
        if ($Only -eq 'restore' -and $name -notin $selected) { continue }
        if ($Only -eq 'widgets' -and $name -eq '정렬판') { continue }
        if ($titles.ContainsKey($Only) -and $titles[$Only] -ne $name) { continue }
        $path = $apps[$name]
        if (!(Test-Path -LiteralPath $path -PathType Leaf)) {
            if ($titles.ContainsKey($Only)) { $errorsFound += $name }
            continue
        }
        if (Test-WidgetRunning $running $path) { continue }
        try {

            if ($path -eq $usage) {
                Start-Process -FilePath "$PSHOME\powershell.exe" -ArgumentList ('-NoProfile -STA -ExecutionPolicy Bypass -WindowStyle Hidden -File "'+$path+'"') -WindowStyle Hidden
            } else {
                Start-Process -FilePath $python -ArgumentList ('"'+$path+'"') -WorkingDirectory (Split-Path $path) -WindowStyle Hidden
            }
            $started += $name
        } catch { $errorsFound += $name }
    }
    if ($started.Count) {
        Start-Sleep -Seconds 4
        $running = @(Get-WidgetCommands)
        foreach ($name in $started) {
            if (!(Test-WidgetRunning $running $apps[$name])) { $errorsFound += $name }
        }
    }
    if ($errorsFound.Count) {
        Add-Type -AssemblyName PresentationFramework
        [void][Windows.MessageBox]::Show("실행을 확인하지 못한 위젯이 있습니다.`n"+($errorsFound -join ', '),'위젯 모두 켜기')
    }
} catch {
    Add-Type -AssemblyName PresentationFramework
    [void][Windows.MessageBox]::Show('위젯 실행 상태를 확인하지 못했습니다. 잠시 뒤 다시 시도해 주세요.','위젯 모두 켜기')
} finally {
    if ($entered) { $gate.ReleaseMutex() }
    $gate.Dispose()
}