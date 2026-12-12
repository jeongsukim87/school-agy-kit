#requires -Version 5.1
[CmdletBinding(DefaultParameterSetName = 'Default')]
param(
    [string]$WorkRepoUrl = 'https://github.com/workcalmkite-hue/neis-automation-kit',

    [Parameter(Mandatory = $true, ParameterSetName = 'All')]
    [switch]$All,

    [Parameter(Mandatory = $true, ParameterSetName = 'Only')]
    [AllowEmptyString()]
    [string[]]$Only,

    [string]$WorkRoot,

    [Parameter(Mandatory = $true, ParameterSetName = 'PrepareOnly')]
    [switch]$PrepareOnly
)

$ErrorActionPreference = 'Stop'

function Stop-Installation {
    param([string]$Message)

    Write-Host $Message -ForegroundColor Red
    exit 1
}

trap {
    Stop-Installation '설치 중 문제가 생겼습니다. 위에 표시된 단계와 폴더 접근 권한을 확인해 주세요.'
}

function Invoke-InstallCommand {
    param(
        [string]$Command,
        [string[]]$Arguments
    )

    # Windows PowerShell 5.1에서는 외부 명령의 오류 출력을 모아 종료 코드와 함께 확인합니다.
    $ErrorActionPreference = 'Continue'
    $global:LASTEXITCODE = 0
    try {
        $output = @(& $Command @Arguments 2>&1)
        [pscustomobject]@{ ExitCode = $global:LASTEXITCODE; Output = $output }
    } catch {
        [pscustomobject]@{ ExitCode = 1; Output = @($_) }
    }
}

function Show-InstallCommandFailure {
    param([pscustomobject]$Result)

    Write-Host "자식 프로세스 종료 코드 $($Result.ExitCode) · 출력 마지막 20줄" -ForegroundColor Yellow
    $lines = ($Result.Output -join [Environment]::NewLine) -split '\r\n|\r|\n'
    foreach ($line in ($lines | Select-Object -Last 20)) {
        $safe = $line -replace '(?i)(\b(?:bearer|basic)\s+)\S+', '$1***'
        $safe = $safe -replace '(?i)((?:\b[\w.-]*token|\b[\w.-]*api[-_ ]?key|\b[\w.-]*secret)["'']?(?:\s*[:=]\s*|\s+))(?:"[^"]*"|''[^'']*''|[^\s,;&"''<>]+)', '$1***'
        $safe = $safe -replace '(?i)(https?://)[^/\s@]+@', '$1[***]'
        $safe = $safe -replace '(?i)\b(?:gh[pousr]_[\w]+|github_pat_[\w]+|sk-[\w-]+|AIza[\w-]+|xox[baprs]-[\w-]+|ya29\.[\w-]+|eyJ[\w-]+\.[\w-]+\.[\w-]*)', '***'
        $safe = $safe -replace '(?i)[\w.!#$%&''*+/=?^_{|}~-]+@[\w-]+(?:\.[\w-]+)+', '***'
        $safe = $safe -replace '(?<![\w.])(?:\+?82[\s.-]*(?:\(0\)\s*\d{1,2}|\(0?\d{1,2}\)|0?\d{1,2})[\s.-]*|\(?0\d{1,2}\)?[\s.-]*|\+\d{1,3}[\s.-]+(?:\(\d{1,4}\)|\d{1,4})[\s.-]+|\(\d{3}\)[\s.-]*|\d{3}[\s.-]+)\d{3,4}[\s.-]*\d{4}(?![\w.])', '***'
        Write-Host $safe
    }
}


function Get-MissingWorkFiles {
    param([string]$Folder)

    foreach ($file in 'setup.ps1', 'requirements.txt') {
        if (-not (Test-Path -LiteralPath (Join-Path $Folder $file) -PathType Leaf)) {
            $file
        }
    }
}

function Read-InstalledPlugins {
    $result = Invoke-InstallCommand $agyCommand.Source @('plugin', 'list', '--json')
    if ($result.ExitCode -ne 0) {
        Show-InstallCommandFailure $result
        throw '설치된 플러그인 목록을 읽을 수 없습니다.'
    }

    $json = ($result.Output | Where-Object { $_ -isnot [System.Management.Automation.ErrorRecord] }) -join [Environment]::NewLine
    if ([string]::IsNullOrWhiteSpace($json)) {
        throw '설치된 플러그인 목록이 비어 있습니다.'
    }
    ConvertFrom-Json -InputObject $json -ErrorAction Stop
}

$git = Get-Command git -CommandType Application -ErrorAction SilentlyContinue
$agyCommand = Get-Command agy -CommandType Application,ExternalScript -ErrorAction SilentlyContinue
$gitStatus = if ($git) { '찾음' } else { '이 창에서 찾지 못함' }
$agyStatus = if ($agyCommand) { '찾음' } else { '이 창에서 찾지 못함' }
$checkStep = if ($PrepareOnly) { '[시작]' } else { '[1/4]' }
Write-Host "$checkStep 명령 확인 · Git: $gitStatus / agy: $agyStatus"


if (-not $PrepareOnly) {
    # 선택 번호와 모든 매니페스트를 설치 상태를 바꾸기 전에 확인합니다.
    $pluginRoot = Join-Path $PSScriptRoot 'plugins'
    $plugins = @(Get-ChildItem -LiteralPath $pluginRoot -Directory |
        Where-Object { $_.Name -match '^[0-9]{2}-' } |
        Sort-Object Name)

    if ($All) {
        $selectedPlugins = $plugins
    } elseif ($PSCmdlet.ParameterSetName -eq 'Only') {
        $availableNumbers = ($plugins | Group-Object -Property { $_.Name.Substring(0, 2) } |
            Where-Object Count -eq 1 | Select-Object -ExpandProperty Name) -join ', '
        $requestedNumbers = $Only -split ',' | ForEach-Object { $_.Trim() } | Select-Object -Unique
        $selectedPlugins = foreach ($number in $requestedNumbers) {
            $matchingPlugins = @()
            if ($number -match '^[0-9]{1,2}$') {
                $prefix = '{0:D2}-' -f [int]$number
                $matchingPlugins = @($plugins | Where-Object { $_.Name.StartsWith($prefix) })
            }
            if ($matchingPlugins.Count -eq 0) {
                $numberLabel = if ($number -match '^-?[0-9]{1,10}$') { "번호 $number" } else { '입력한 번호' }
                Stop-Installation "사용할 수 없는 플러그인 번호입니다. ($numberLabel) 사용 가능한 번호는 $availableNumbers 입니다. 예를 들어 .\install.ps1 -Only 10,11 로 실행하세요."
            }
            if ($matchingPlugins.Count -gt 1) {
                Stop-Installation "키트 안에 번호가 $number 인 폴더가 여러 개 있습니다. 키트 폴더를 확인해 주세요."
            }
            $matchingPlugins[0]
        }
    } else {
        $selectedPlugins = @($plugins | Where-Object { $_.Name -eq '00-기본' })
    }

    if (-not $selectedPlugins) {
        Stop-Installation '설치할 플러그인을 찾지 못했습니다.'
    }

    $pluginNames = @{}
    $pluginPlans = foreach ($plugin in $selectedPlugins) {
        $manifestPath = Join-Path $plugin.FullName 'plugin.json'
        try {
            $manifestText = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8
            $manifest = ConvertFrom-Json -InputObject $manifestText
        } catch {
            Stop-Installation "$($plugin.Name)의 plugin.json을 읽을 수 없습니다. 키트를 다시 받아 주세요."
        }
        if ($manifest -isnot [pscustomobject] -or
            $manifestText.TrimStart()[0] -ne '{' -or
            $manifest.name -isnot [string] -or $manifest.name -notmatch '^[a-zA-Z0-9][a-zA-Z0-9_-]*$' -or
            $manifest.version -isnot [string] -or [string]::IsNullOrWhiteSpace($manifest.version)) {
            Stop-Installation "$($plugin.Name)의 plugin.json에서 이름과 버전을 확인해 주세요."
        }
        if ($pluginNames.ContainsKey($manifest.name)) {
            Stop-Installation '선택한 플러그인 중 plugin.json에 같은 이름을 쓰는 플러그인이 있습니다. 키트 폴더를 확인해 주세요.'
        }
        $pluginNames[$manifest.name] = $true
        [pscustomobject]@{ Folder = $plugin; Name = $manifest.name }
    }
}

if ($PSBoundParameters.ContainsKey('WorkRoot')) {
    if ($WorkRoot -notmatch '^(?:[a-zA-Z]:[\\/]|\\\\[^\\]+\\[^\\]+(?:\\|$))') {
        Stop-Installation '-WorkRoot에는 드라이브 문자나 네트워크 서버 이름부터 시작하는 전체 경로를 넣어 주세요.'
    }
    try {
        $WorkRoot = [IO.Path]::GetFullPath($WorkRoot)
    } catch {
        Stop-Installation '-WorkRoot에 올바른 폴더 경로를 넣어 주세요.'
    }
    $profileRoot = $env:USERPROFILE.TrimEnd('\')
    if ($WorkRoot.Equals($profileRoot, [StringComparison]::OrdinalIgnoreCase)) {
        $workLabel = '%USERPROFILE%'
    } elseif ($WorkRoot.StartsWith($profileRoot + '\', [StringComparison]::OrdinalIgnoreCase)) {
        $workLabel = '%USERPROFILE%' + $WorkRoot.Substring($profileRoot.Length)
    } else {
        $workLabel = '-WorkRoot로 지정한 작업 폴더'
    }
} else {
    $desktop = [Environment]::GetFolderPath('DesktopDirectory')
    if (-not $desktop) {
        Stop-Installation '바탕화면을 찾지 못했습니다. -WorkRoot에 작업 폴더 경로를 넣어 주세요.'
    }
    $WorkRoot = Join-Path $desktop 'obsidian'
    $workLabel = '바탕화면\obsidian'
}

if (-not $PrepareOnly) {
    if (-not $agyCommand) {
        $agyPath = Join-Path $env:USERPROFILE '.gemini\bin\agy.exe'
        if (Test-Path -LiteralPath $agyPath -PathType Leaf) {
            Write-Host '이 PowerShell에서 등록하려면 다음 명령을 복사해 실행하세요.'
            Write-Host '& (Join-Path $env:USERPROFILE ".gemini\bin\agy.exe") install'
        }
        Stop-Installation '안티그래비티 터미널에서 agy install을 실행하고, 새 PowerShell에서 agy --version을 확인한 뒤 다시 실행하세요.'
    }
}

$workStep = if ($PrepareOnly) { '[1/2]' } else { '[2/4]' }
Write-Host "$workStep 작업 폴더를 확인합니다. ($workLabel)"
if (Test-Path -LiteralPath $WorkRoot) {
    $missingFiles = @(Get-MissingWorkFiles $WorkRoot)
    if ($missingFiles.Count -gt 0) {
        Stop-Installation "기존 위치는 그대로 두었습니다. ($workLabel) 업무 폴더에 $($missingFiles -join ', ') 파일이 있는지 확인하거나 -WorkRoot로 다른 폴더를 지정해 주세요."
    }
    Write-Host '기존 작업 폴더를 사용합니다.'
} else {
    if ([string]::IsNullOrWhiteSpace($WorkRepoUrl)) {
        Stop-Installation '강사가 알려 준 업무 코드 저장소 주소를 -WorkRepoUrl에 넣어 주세요.'
    }
    if (-not $git) {
        Stop-Installation 'Git을 설치하고 새 PowerShell 창에서 다시 실행해 주세요.'
    }

    $target = $WorkRoot.TrimEnd('\', '/')
    $parent = [IO.Path]::GetDirectoryName($target)
    if (-not $parent -or $target -eq [IO.Path]::GetPathRoot($WorkRoot).TrimEnd('\', '/')) {
        Stop-Installation '-WorkRoot에 드라이브나 공유 폴더 바로 아래의 작업 폴더를 지정해 주세요.'
    }
    $stage = Join-Path $parent ('school-agy-clone-' + [guid]::NewGuid().ToString('N'))
    $stageCreated = $false
    $workError = $null
    try {
        [IO.Directory]::CreateDirectory($parent) | Out-Null
        New-Item -Path $stage -ItemType Directory | Out-Null
        $stageCreated = $true
        $clone = Invoke-InstallCommand $git.Source @('clone', '--', $WorkRepoUrl, $stage)
        if ($clone.ExitCode -ne 0) {
            Show-InstallCommandFailure $clone
            $diagnostic = $clone.Output -join [Environment]::NewLine
            if ($diagnostic -match '(?im)(?:connect|connection|port)[^\r\n]*\b443\b|\b443\b[^\r\n]*(?:connect|timed out|refused)') {
                $workError = '작업 폴더를 받지 못했습니다. 인터넷 연결 확인 후 다시 실행해 주세요. 학교망에서는 GitHub 접속이 되는지도 확인해 주세요.'
            } else {
                $workError = '작업 폴더를 받지 못했습니다. 저장소 주소와 접근 권한을 확인해 주세요.'
            }
        } else {
            $missingFiles = @(Get-MissingWorkFiles $stage)
            if ($missingFiles.Count -gt 0) {
                $workError = "받은 저장소에 $($missingFiles -join ', ') 파일이 없습니다. 강사에게 저장소 주소를 확인해 주세요."
            } else {
                # 이동 직전에 같은 이름의 폴더가 생겨도 내용을 합치거나 덮어쓰지 않습니다.
                [IO.Directory]::Move($stage, $target)
            }
        }
    } catch {
        $workError = "작업 폴더를 준비하지 못했습니다. ($workLabel) 같은 이름의 항목이 있는지와 폴더에 쓸 권한이 있는지 확인해 주세요."
    } finally {
        if ($stageCreated -and (Test-Path -LiteralPath $stage -PathType Container)) {
            Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
    if ($workError) {
        Stop-Installation $workError
    }
}

$pythonStep = if ($PrepareOnly) { '[2/2]' } else { '[3/4]' }
Write-Host "$pythonStep 파이썬 가상환경(.venv)과 필요한 부품을 준비합니다. 몇 분 걸릴 수 있습니다."
$setupPath = Join-Path $WorkRoot 'setup.ps1'
$windowsPowerShell = Join-Path $PSHOME 'powershell.exe'
$setup = Invoke-InstallCommand $windowsPowerShell @('-NoProfile', '-File', $setupPath, '-Widget')
if ($setup.ExitCode -ne 0) {
    Show-InstallCommandFailure $setup
    $detail = $setup.Output -join [Environment]::NewLine
    $nextStep = switch -Regex ($detail) {
        '파이썬을 자동으로 깔지 못했습니다' { 'Python 3.10 이상을 설치하고 새 PowerShell에서 설치를 다시 실행하세요.'; break }
        '\.venv 폴더가 너무 낮은 파이썬|가상환경 만들기 에 실패' { '작업 폴더의 쓰기 권한을 확인하고 .venv가 있으면 이름을 바꾼 뒤 설치를 다시 실행하세요.'; break }
        '패키지 설치 에 실패|브라우저 제어 도구 설치 에 실패' { '인터넷 연결과 패키지·Chromium 다운로드 접근이 가능한지 확인한 뒤 설치를 다시 실행하세요.'; break }
        default { '위 출력에서 처음 실패한 단계를 확인해 해결한 뒤 설치를 다시 실행하세요.' }
    }
    Stop-Installation $nextStep
}

if ($PrepareOnly) {
    Write-Host "작업 폴더와 파이썬을 준비했습니다. ($workLabel)"
    return
}

Write-Host '[4/4] 선택한 학교업무 플러그인을 설치합니다.'
try {
    $installedPlugins = @(Read-InstalledPlugins)
} catch {
    Stop-Installation '설치된 플러그인 목록을 읽지 못했습니다. 안티그래비티와 agy를 확인해 주세요.'
}

$replaceFlag = $null
if ($installedPlugins | Where-Object { $pluginNames.ContainsKey([string]$_.name) }) {
    $installHelp = Invoke-InstallCommand $agyCommand.Source @('plugin', 'install', '--help')
    if ($installHelp.ExitCode -eq 0) {
        $helpText = $installHelp.Output -join [Environment]::NewLine
        if ($helpText -match '(?im)^\s*(?:-\w,\s*)?(--replace|--force)(?:[ \t]+)[^\r\n]*(?:replace|overwrite|reinstall)[^\r\n]*(?:existing|installed|plugin)') {
            $replaceFlag = $Matches[1]
        }
    } else {
        Show-InstallCommandFailure $installHelp
        Write-Host '기존 버전을 백업한 뒤 기본 재설치 절차를 진행합니다.'
    }
}

foreach ($plan in $pluginPlans) {
    $plugin = $plan.Folder
    $existing = @($installedPlugins | Where-Object { $_.name -eq $plan.Name })
    if ($existing.Count -gt 1) {
        Stop-Installation "$($plugin.Name)의 기존 버전이 여러 개 있습니다. 안티그래비티에서 설치 목록을 확인해 주세요."
    }

    $installArguments = @('plugin', 'install', $plugin.FullName)
    if ($existing.Count -eq 0) {
        Write-Host "$($plugin.Name) 플러그인을 설치합니다."
        $result = Invoke-InstallCommand $agyCommand.Source $installArguments
        if ($result.ExitCode -ne 0) {
            Show-InstallCommandFailure $result
            Stop-Installation "$($plugin.Name) 설치를 완료하지 못했습니다. 안티그래비티를 확인한 뒤 다시 실행해 주세요."
        }
        continue
    }

    $backupName = 'school-agy-backup-' + [guid]::NewGuid().ToString('N')
    $backupRoot = Join-Path $env:TEMP $backupName
    $backupLabel = '%TEMP%\' + $backupName
    $backupCreated = $false
    try {
        $installedFolder = Get-Item -LiteralPath $existing[0].path
        if (-not $installedFolder.PSIsContainer) {
            throw '기존 플러그인 폴더가 필요합니다.'
        }
        $installedName = $installedFolder.Name
        New-Item -Path $backupRoot -ItemType Directory | Out-Null
        $backupCreated = $true
        $backupPath = Join-Path $backupRoot $installedName
        Copy-Item -LiteralPath $installedFolder.FullName -Destination $backupPath -Recurse -Force
    } catch {
        if ($backupCreated) {
            Remove-Item -LiteralPath $backupRoot -Recurse -Force -ErrorAction SilentlyContinue
        }
        Stop-Installation "$($plugin.Name)의 기존 버전을 백업하지 못했습니다. 안티그래비티에서 설치 상태를 확인해 주세요."
    }

    Write-Host "$($plugin.Name) 플러그인을 다시 설치합니다."
    if ($replaceFlag) {
        $installArguments += $replaceFlag
    } else {
        $removed = Invoke-InstallCommand $agyCommand.Source @('plugin', 'uninstall', $installedName)
        if ($removed.ExitCode -ne 0) {
            Show-InstallCommandFailure $removed
            Stop-Installation "$($plugin.Name)의 기존 버전을 제거하지 못했습니다. 파일 탐색기에서 $backupLabel 백업을 확인해 주세요."
        }
    }

    $result = Invoke-InstallCommand $agyCommand.Source $installArguments
    if ($result.ExitCode -eq 0) {
        Remove-Item -LiteralPath $backupRoot -Recurse -Force -ErrorAction SilentlyContinue
        continue
    }

    Show-InstallCommandFailure $result
    Write-Warning "$($plugin.Name) 재설치에 실패해 기존 버전을 복구합니다."
    try {
        # 설치 도중 등록된 항목이 있으면 정리한 뒤 백업한 버전을 다시 등록합니다.
        $currentPlugins = @(Read-InstalledPlugins | Where-Object { $_.name -eq $plan.Name })
        foreach ($current in $currentPlugins) {
            $currentName = Split-Path -Path $current.path -Leaf
            $removed = Invoke-InstallCommand $agyCommand.Source @('plugin', 'uninstall', $currentName)
            if ($removed.ExitCode -ne 0) {
                Show-InstallCommandFailure $removed
                throw '설치 중 등록된 항목을 제거할 수 없습니다.'
            }
        }
        $restored = Invoke-InstallCommand $agyCommand.Source @('plugin', 'install', $backupPath)
        if ($restored.ExitCode -ne 0) {
            Show-InstallCommandFailure $restored
            throw '백업한 버전을 설치할 수 없습니다.'
        }
    } catch {
        Stop-Installation "$($plugin.Name)의 기존 버전을 자동으로 복구하지 못했습니다. 파일 탐색기 주소창에 $backupLabel 을 입력하면 백업을 열 수 있습니다."
    }
    Remove-Item -LiteralPath $backupRoot -Recurse -Force -ErrorAction SilentlyContinue
    Stop-Installation "$($plugin.Name) 재설치에 실패했지만 기존 버전을 복구했습니다."
}

Write-Host "안티그래비티에서 작업 폴더를 열고 앱을 재시작한 다음 /점검을 입력해 보세요. ($workLabel)"
Write-Host '인증서 선택, 코덱스·깃허브 로그인, 구글 동의는 해당 기능을 처음 쓸 때 선생님이 직접 진행하세요.'
