param(
    [string]$Root
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [Console]::OutputEncoding
$unknownStatus = '❔ 확인 못 함'
$unknownNotice = '안티 안에서는 확인이 막힐 수 있어요. 바깥 PowerShell 에서 점검.ps1 을 직접 돌려 보세요.'
$hasUnknownStatus = $false

function Find-Tool {
    param([string]$Name)
    $command = Get-Command -Name $Name -CommandType Application -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if ($command) { return $command.Source }
}

function Invoke-ToolCheck {
    param([string]$Path, [string[]]$Arguments)

    $invocation = ConvertTo-Json -InputObject @{ Path = $Path; Arguments = $Arguments } -Compress
    $job = Start-Job -ArgumentList $invocation -ScriptBlock {
        param([string]$invocationJson)

        $tool = ConvertFrom-Json -InputObject $invocationJson
        $toolArguments = [string[]]$tool.Arguments

        $ErrorActionPreference = 'Continue'
        [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
        $lines = @(& $tool.Path @toolArguments 2>&1 | ForEach-Object { $_.ToString() })
        [pscustomobject]@{
            ExitCode = $LASTEXITCODE
            Lines    = $lines
        }
    }
    try {
        $finished = Wait-Job -Job $job -Timeout 15
        if (-not $finished -or $finished.State -ne 'Completed') { return $null }
        return $job.ChildJobs[0].Output
    }
    finally {
        Remove-Job -Job $job -Force -ErrorAction SilentlyContinue
    }
}

function Write-BooleanStatus {
    param([bool]$Found, [string]$Present, [string]$Missing)
    if ($Found) { "✅ 됨 | $Present" }
    else { "⬜ 안 깔림 | $Missing" }
}

function Write-Check {
    param([string]$Label, [scriptblock]$Check)
    try {
        $result = & $Check
    }
    catch {
        $result = "$unknownStatus | 점검을 마치지 못했습니다."
    }
    if ($result -like "$unknownStatus | *") {
        $script:hasUnknownStatus = $true
    }
    Write-Output "| $Label | $result |"
}

function Get-KitRoot {
    $directory = Get-Item -LiteralPath $PSScriptRoot
    while ($directory) {
        if (Test-Path -LiteralPath (Join-Path $directory.FullName 'show_config.py') -PathType Leaf) {
            return $directory.FullName
        }
        $directory = $directory.Parent
    }
    return (Get-Location).Path
}

function Write-AgyListStatus {
    param([string]$Section)
    if (-not $agy) { return '⬜ 안 깔림 | agy 명령을 찾지 못했습니다.' }
    $result = Invoke-ToolCheck $agy @($Section, 'list')
    if ($null -eq $result -or $result.ExitCode -ne 0) {
        return "$unknownStatus | 목록을 확인하지 못했습니다."
    }

    $lines = @($result.Lines | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
    if ($Section -eq 'plugin') {
        if ($lines.Count -eq 1 -and $lines[0] -eq 'No plugins installed.') {
            return '✅ 됨 | 플러그인 0개.'
        }
        $header = '^Installed plugins:\s*$'
        $item = '^-\s+\S.*?\s+\('
        $unit = '플러그인'
    }
    else {
        if ($lines.Count -eq 1 -and $lines[0] -eq 'No MCP servers configured.') {
            return '✅ 됨 | MCP 서버 0개.'
        }
        $header = '^\s*NAME\s+TYPE\s+STATUS\s+COMMAND/URL\s*$'
        $item = '^\s*\S.*?\s{2,}(?:stdio|http|sse)\s{2,}(?:enabled|disabled)(?:\s{2,}.*)?\s*$'
        $unit = 'MCP 서버'
    }

    if ($lines.Count -lt 2 -or $lines[0] -notmatch $header) {
        return "$unknownStatus | 목록 형식을 확인하지 못했습니다."
    }

    $count = 0
    foreach ($line in ($lines | Select-Object -Skip 1)) {
        if ($line -match $item) {
            $count++
        }
        elseif ($Section -ne 'plugin' -or $count -eq 0 -or $line -notmatch '^\s+\S') {
            return "$unknownStatus | 목록 항목을 셀 수 없습니다."
        }
    }
    return "✅ 됨 | $unit ${count}개."
}

Write-Output '| 항목 | 상태 | 설명 |'
Write-Output '|---|---|---|'

$isWindowsHost = $env:OS -eq 'Windows_NT'
$workFolder = $Root
$agy = $null

Write-Check '작업 폴더' {
    if (-not $workFolder) { $script:workFolder = Get-KitRoot }
    $hasMarker = (Test-Path -LiteralPath (Join-Path $workFolder '시작하기.md') -PathType Leaf) -or
        (Test-Path -LiteralPath (Join-Path $workFolder 'show_config.py') -PathType Leaf)
    Write-BooleanStatus $hasMarker '키트 파일을 찾았습니다.' '시작하기.md 또는 show_config.py를 찾지 못했습니다.'
}
Write-Check '파이썬 가상환경' {
    if (-not $isWindowsHost) { return '➖ 해당 없음 | 윈도우용 가상환경 점검입니다.' }
    $found = Test-Path -LiteralPath (Join-Path $workFolder '.venv\Scripts\python.exe') -PathType Leaf
    Write-BooleanStatus $found '가상환경 파이썬을 찾았습니다.' '가상환경 파이썬을 찾지 못했습니다.'
}
Write-Check '설정 파일' {
    if (-not $isWindowsHost) { return '➖ 해당 없음 | 윈도우용 설정 위치 점검입니다.' }
    # teacher_config.py와 같은 순서로 검사한다. 파일 내용은 읽지 않는다.
    if ($env:NEIS_CONFIG_DIR) {
        $path = Join-Path $env:NEIS_CONFIG_DIR 'teacher_config.json'
    } else {
        $local = if ($env:LOCALAPPDATA) { $env:LOCALAPPDATA } else { $env:USERPROFILE }
        if (-not $local) { return "$unknownStatus | 설정 파일 위치를 확인하지 못했습니다." }
        $path = Join-Path $local 'neis-automation\teacher_config.json'
        $packages = Join-Path $local 'Packages'
        if (Test-Path -LiteralPath $packages -PathType Container) {
            foreach ($dir in Get-ChildItem -LiteralPath $packages -Directory -Filter 'Claude_*') {
                $candidate = Join-Path $dir.FullName 'LocalCache\Local\neis-automation\teacher_config.json'
                if (Test-Path -LiteralPath $candidate -PathType Leaf) { $path = $candidate; break }
            }
        }
    }
    if (Test-Path -LiteralPath $path -PathType Leaf) { return '✅ 됨 | 설정 파일이 있습니다.' }
    return '🔑 선생님 로그인 필요 | 설정 마법사를 완료해 주세요.'
}
Write-Check '인증서 파일' {
    if (-not $isWindowsHost) { return '➖ 해당 없음 | 윈도우용 교육행정 인증서 위치 점검입니다.' }
    $certificateFolder = 'C:\GPKI\Certificate\class2'
    $count = 0
    if (Test-Path -LiteralPath $certificateFolder -PathType Container) {
        $count = @(Get-ChildItem -LiteralPath $certificateFolder -File -Force).Count
    }
    Write-BooleanStatus ($count -gt 0) "파일 $count 개." '파일 0개.'
}
Write-Check '크롬' {
    $chrome = Find-Tool 'chrome'
    if ($isWindowsHost -and -not $chrome) {
        $locations = @($env:ProgramFiles, [Environment]::GetEnvironmentVariable('ProgramFiles(x86)'), $env:LOCALAPPDATA)
        foreach ($location in $locations) {
            if ($location -and (Test-Path -LiteralPath (Join-Path $location 'Google\Chrome\Application\chrome.exe') -PathType Leaf)) {
                $chrome = $true
                break
            }
        }
        if (-not $chrome) {
            foreach ($registryPath in @(
                'HKCU:\Software\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe'
                'HKLM:\Software\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe'
            )) {
                if (Test-Path -LiteralPath $registryPath) {
                    $chromePath = (Get-Item -LiteralPath $registryPath).GetValue('')
                    if ($chromePath -and (Test-Path -LiteralPath $chromePath -PathType Leaf)) {
                        $chrome = $true
                        break
                    }
                }
            }
        }
    }
    Write-BooleanStatus ([bool]$chrome) '크롬을 찾았습니다.' '크롬을 찾지 못했습니다.'
}

foreach ($tool in @(
    @{ Label = 'Git'; Name = 'git' }
    @{ Label = 'Node.js'; Name = 'node' }
    @{ Label = 'uv'; Name = 'uv' }
)) {
    Write-Check $tool.Label {
        $found = Find-Tool $tool.Name
        Write-BooleanStatus ([bool]$found) '명령을 찾았습니다.' '명령을 찾지 못했습니다.'
    }
}

Write-Check '코덱스' {
    $codex = Find-Tool 'codex'
    if (-not $codex) { return '⬜ 안 깔림 | 코덱스 명령을 찾지 못했습니다.' }
    $login = Invoke-ToolCheck $codex @('login', 'status')
    if ($null -ne $login -and $login.ExitCode -eq 0 -and $login.Lines -match '^\s*Logged in\b') {
        return '✅ 됨 | 로그인되어 있습니다.'
    }
    if ($null -ne $login -and $login.Lines -match '^\s*Not logged\b') {
        return '🔑 선생님 로그인 필요 | 코덱스에 직접 로그인해 주세요.'
    }
    return "$unknownStatus | 로그인 상태를 확인하지 못했습니다."
}
Write-Check 'agy' {
    $script:agy = Find-Tool 'agy'
    if ($agy) { return '✅ 됨 | 이 창에서 agy 명령을 찾았습니다.' }
    if ($env:USERPROFILE) {
        $bundledAgy = Join-Path $env:USERPROFILE '.gemini\bin\agy.exe'
        if (Test-Path -LiteralPath $bundledAgy -PathType Leaf) {
            $script:agy = $bundledAgy
            return '⚠️ PATH 등록 필요 | agy.exe 파일은 있으나 이 창에서 agy 명령을 찾지 못했습니다. 등록 후 새 PowerShell 창에서 agy --version을 확인하세요.'
        }
    }
    return '⬜ 안 깔림 | 이 창에서 agy 명령을 찾지 못했고 기본 위치에 agy.exe 파일도 없습니다.'
}
Write-Check 'agy 플러그인 수' { Write-AgyListStatus 'plugin' }
Write-Check 'agy MCP 수' { Write-AgyListStatus 'mcp' }
Write-Check '리모트' {
    if (-not $agy) { return '⬜ 안 깔림 | agy 명령을 찾지 못했습니다.' }
    $result = Invoke-ToolCheck $agy @('remote-control', 'status')
    if ($null -eq $result -or $result.ExitCode -ne 0) {
        return "$unknownStatus | 리모트 등록 상태를 확인하지 못했습니다."
    }
    if ($result.Lines -match '^\s*Daemon status:\s*not registered\s*$') {
        return "$unknownStatus | 등록 표시가 없습니다. 웹 기기 목록도 확인하세요."
    }
    if ($result.Lines -match '^\s*Daemon status:\s*\S') {
        return '✅ 됨 | 리모트 상태를 확인했습니다.'
    }
    return "$unknownStatus | 리모트 등록 상태를 확인하지 못했습니다."
}
Write-Check '깃허브 로그인' {
    $github = Find-Tool 'gh'
    if (-not $github) { return '⬜ 안 깔림 | gh 명령을 찾지 못했습니다.' }
    $result = Invoke-ToolCheck $github @('auth', 'status')
    if ($null -ne $result -and $result.ExitCode -eq 0 -and
        $result.Lines -match '^\s*(?:✓\s+)?Logged in (?:to|as)\s+\S') {
        return '✅ 됨 | 로그인되어 있습니다.'
    }
    if ($null -ne $result -and
        $result.Lines -match '^\s*(?:(?:You are|You.re)\s+)?Not logged\b') {
        return '🔑 선생님 로그인 필요 | 깃허브에 직접 로그인해 주세요.'
    }
    return "$unknownStatus | 로그인 상태를 확인하지 못했습니다."
}

if ($hasUnknownStatus) {
    Write-Output ''
    Write-Output $unknownNotice
}
