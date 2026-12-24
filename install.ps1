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

[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)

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
    $global:LASTEXITCODE = -1
    try {
        $output = @(& $Command @Arguments 2>&1)
        [pscustomobject]@{ ExitCode = $global:LASTEXITCODE; Output = $output }
    } catch {
        [pscustomobject]@{ ExitCode = 1; Output = @($_) }
    }
}

function Show-InstallCommandFailure {
    param([pscustomobject]$Result)

    Write-Host "외부 명령 종료 코드 $($Result.ExitCode). 개인정보 보호를 위해 원문 출력은 생략합니다." -ForegroundColor Yellow
}

function Get-MissingWorkFiles {
    param([string]$Folder)

    foreach ($file in 'setup.ps1', 'requirements.txt') {
        if (-not (Test-Path -LiteralPath (Join-Path $Folder $file) -PathType Leaf)) {
            $file
        }
    }
}

function Install-ClickConfirmation {
    param([string]$Folder, [string]$GitPath, [string]$Assets)
    $entry = Join-Path $Folder 'widget\바로가기위젯.pyw'
    if (-not (Test-Path -LiteralPath $entry -PathType Leaf)) { return $false }
    $code = [IO.File]::ReadAllText($entry)
    if ($code.Contains('t=text: self.request_click(s, c, t)') -and $code.Contains('def request_click(')) { return $true }
    # 배포한 두 원본만 변경한다. 줄바꿈과 UTF-8 BOM은 비교에서 제외한다.
    $sha = [Security.Cryptography.SHA256]::Create()
    try {
        $bytes = [Text.Encoding]::UTF8.GetBytes($code.Replace("`r`n", "`n"))
        $hash = [BitConverter]::ToString($sha.ComputeHash($bytes)).Replace('-', '')
    } finally { $sha.Dispose() }
    if ($hash -notin @('da59ded89944cf7added54c042942b97eed9202f1ad3d90b8c0b4ad5557cadeb', 'be3536e7daec9ee016ad13f0491208fb6abccd37e9ce59ea2e6ccb67d7f4166d') -or -not $GitPath) { return $false }
    $patch = Join-Path $Assets 'confirm.patch'
    $argsList = @('-C', $Folder, 'apply', '--ignore-space-change', '--whitespace=nowarn', '--', $patch)
    $result = Invoke-InstallCommand $GitPath $argsList
    return ($result.ExitCode -eq 0 -and [IO.File]::ReadAllText($entry).Contains('t=text: self.request_click(s, c, t)'))
}

function Install-WidgetMode {
    param([string]$Folder, [string]$GitPath, [string]$Assets)

    $widget = Join-Path $Folder 'widget'
    $entry = Join-Path $widget '바로가기위젯.pyw'
    $helper = Join-Path $widget 'widget_connection.py'
    $patch = Join-Path $Assets 'connection.patch'
    $source = Join-Path $Assets 'widget_connection.py'
    foreach ($path in @($entry, $source, $patch, (Join-Path $Folder 'run_vpn.py'))) {
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return $false }
    }
    if (Test-Path -LiteralPath $helper) {
        # 원본에 기능이 포함된 경우에도 알 수 없는 버전을 덮어쓰지 않습니다.
        return ((Get-FileHash -LiteralPath $helper).Hash -eq (Get-FileHash -LiteralPath $source).Hash -and
                [IO.File]::ReadAllText($entry).Contains('self.network.request(site, cmd, text)'))
    }

    $apply = @('-C', $Folder, 'apply', '--ignore-space-change', '--whitespace=nowarn')
    $check = Invoke-InstallCommand $GitPath ($apply + @('--check', '--', $patch))
    if ($check.ExitCode -ne 0) { return $false }
    $update = Invoke-InstallCommand $GitPath ($apply + @('--', $patch))
    if ($update.ExitCode -ne 0) { return $false }
    [IO.File]::Copy($source, $helper, $false)
    return ([IO.File]::ReadAllText($entry).Contains('self.network.request(site, cmd, text)') -and
            (Get-FileHash -LiteralPath $helper).Hash -eq (Get-FileHash -LiteralPath $source).Hash)
}

function Install-WidgetFold {
    param([string]$Folder, [string]$GitPath, [string]$Assets)

    $entry = Join-Path $Folder 'widget\바로가기위젯.pyw'
    $patch = Join-Path $Assets 'fold.patch'
    if (-not $GitPath -or -not (Test-Path -LiteralPath $entry -PathType Leaf) -or
        -not (Test-Path -LiteralPath $patch -PathType Leaf)) { return $false }
    $code = [IO.File]::ReadAllText($entry)
    if (-not $code.Contains('def request_click(') -or
        -not $code.Contains('self.network.request(site, cmd, text)')) { return $false }

    $apply = @('-C', $Folder, 'apply', '--ignore-space-change', '--whitespace=nowarn')
    $labelPatch = Join-Path $Assets 'fold-label.patch'
    $palettePatch = Join-Path $Assets 'palette.patch'
    $dragPatch = Join-Path $Assets 'drag.patch'
    $smoothPatch = Join-Path $Assets 'smooth.patch'
    $sizePatch = Join-Path $Assets 'size.patch'
    foreach ($asset in @($labelPatch, $palettePatch, $dragPatch, $smoothPatch, $sizePatch)) {
        if (-not (Test-Path -LiteralPath $asset -PathType Leaf)) { return $false }
    }
    # 기존 설치는 마지막으로 적용된 패치를 확인한 후 이어서 설치한다.
    $pending = @($patch, $labelPatch, $palettePatch, $dragPatch, $smoothPatch, $sizePatch)
    $previous = $null
    if ($code.Contains('def size_dialog(')) {
        $previous = $sizePatch
        $pending = @()
    } elseif ($code.Contains('def chip_region(')) {
        $previous = $smoothPatch
        $pending = @($sizePatch)
    } elseif ($code.Contains('def bind_move(')) {
        $previous = $dragPatch
        $pending = @($smoothPatch, $sizePatch)
    } elseif ($code.Contains('self.swatches =')) {
        $previous = $palettePatch
        $pending = @($dragPatch, $smoothPatch, $sizePatch)
    } elseif ($code.Contains('def build_chip(')) {
        $previous = $labelPatch
        $pending = @($palettePatch, $dragPatch, $smoothPatch, $sizePatch)
    } elseif ($code.Contains('def toggle_fold(') -or $code.Contains('def set_folded(') -or $code.Contains('shortcut_folded')) {
        $previous = $patch
        $pending = @($labelPatch, $palettePatch, $dragPatch, $smoothPatch, $sizePatch)
    }
    if ($previous) {
        $reverse = Invoke-InstallCommand $GitPath ($apply + @('--reverse', '--check', '--', $previous))
        if ($reverse.ExitCode -ne 0) { return $false }
    }
    foreach ($next in $pending) {
        $check = Invoke-InstallCommand $GitPath ($apply + @('--check', '--', $next))
        if ($check.ExitCode -ne 0) { return $false }
        $update = Invoke-InstallCommand $GitPath ($apply + @('--', $next))
        if ($update.ExitCode -ne 0) { return $false }
    }
    return [IO.File]::ReadAllText($entry).Contains('def size_dialog(')
}

function Get-WorkTextHash {
    param([string]$Path)
    # 줄바꿈과 UTF-8 BOM 차이는 같은 파일로 봅니다.
    $sha = [Security.Cryptography.SHA256]::Create()
    try {
        $bytes = [Text.Encoding]::UTF8.GetBytes([IO.File]::ReadAllText($Path).Replace("`r`n", "`n"))
        [BitConverter]::ToString($sha.ComputeHash($bytes)).Replace('-', '').ToLowerInvariant()
    } finally { $sha.Dispose() }
}

function Install-WorkUpdate {
    # 출장·품의 훑기 등 추가 기능을 업무 폴더에 넣습니다.
    # 사용자가 고친 파일이 하나라도 있으면 아무것도 바꾸지 않고 $false를 돌려줍니다.
    param([string]$Folder, [string]$Assets)

    $manifestPath = Join-Path $Assets 'manifest.json'
    if (-not (Test-Path -LiteralPath $manifestPath -PathType Leaf)) { return $false }
    $manifest = [IO.File]::ReadAllText($manifestPath) | ConvertFrom-Json
    $changes = @()
    foreach ($item in $manifest.files) {
        $relative = $item.path.Replace('/', '\')
        $source = Join-Path (Join-Path $Assets 'files') $relative
        $target = Join-Path $Folder $relative
        if (-not (Test-Path -LiteralPath $source -PathType Leaf) -or
            (Get-WorkTextHash $source) -ne $item.sha256) { return $false }
        $exists = Test-Path -LiteralPath $target
        if ($exists) {
            if (-not (Test-Path -LiteralPath $target -PathType Leaf)) { return $false }
            $current = Get-WorkTextHash $target
            if ($current -eq $item.sha256) { continue }
            if ($current -notin @($item.replaces)) { return $false }
        }
        $changes += [pscustomobject]@{ Relative = $relative; Source = $source; Target = $target; Exists = $exists }
    }
    if ($changes.Count -eq 0) { return $true }

    $backup = Join-Path $env:LOCALAPPDATA ('school-agy-kit\work-before-' + [guid]::NewGuid().ToString('N'))
    foreach ($change in ($changes | Where-Object Exists)) {
        $saved = Join-Path $backup $change.Relative
        [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($saved))
        [IO.File]::Copy($change.Target, $saved, $false)
    }
    $done = @()
    try {
        foreach ($change in $changes) {
            [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($change.Target))
            $done += $change
            [IO.File]::Copy($change.Source, $change.Target, $true)
        }
    } catch {
        foreach ($change in $done) {
            if ($change.Exists) { [IO.File]::Copy((Join-Path $backup $change.Relative), $change.Target, $true) }
            elseif (Test-Path -LiteralPath $change.Target) { Remove-Item -LiteralPath $change.Target -Force }
        }
        return $false
    }
    return $true
}

function Install-StageUpdate {
    # 방금 받은 임시 폴더 전용. 원본 저장소가 바뀌었으면 시험을 마친 판으로 맞춘 뒤 적용합니다.
    param([string]$Folder, [string]$GitPath, [string]$Assets)
    if (Install-WorkUpdate $Folder $Assets) { return $true }
    $base = ([IO.File]::ReadAllText((Join-Path $Assets 'manifest.json')) | ConvertFrom-Json).base
    if ($base -notmatch '^[0-9a-f]{40}$') { return $false }
    $reset = Invoke-InstallCommand $GitPath @('-C', $Folder, 'reset', '--hard', $base)
    return ($reset.ExitCode -eq 0 -and (Install-WorkUpdate $Folder $Assets))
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
    if ($json.Trim() -eq 'null') {
        $plain = Invoke-InstallCommand $agyCommand.Source @('plugin','list')
        if ($plain.ExitCode -eq 0 -and ($plain.Output -join '').Trim() -eq 'No plugins installed.') { return }
        throw '목록 응답 누락'
    }
    if ($json.TrimStart()[0] -ne '[') { throw '목록 형식 오류' }
    $items = ConvertFrom-Json -InputObject $json -ErrorAction Stop
    if ($null -eq $items -and $json -notmatch '^\s*\[\s*\]\s*$') { throw '목록 항목 누락' }
    foreach ($item in $items) {
        if ([string]::IsNullOrWhiteSpace($item.name) -or $item.enabled -isnot [bool]) {
            throw '목록 항목 오류'
        }
        $item
    }
}

function Test-Registration {
    param($Expected)
    try {
        $rows = @(Read-InstalledPlugins | Where-Object { $_.name -eq $Expected.name })
        return ($rows.Count -eq 1 -and $rows[0].version -eq $Expected.version -and
            $rows[0].enabled -eq $Expected.enabled -and
            (Test-Path -LiteralPath (Join-Path $rows[0].path 'plugin.json') -PathType Leaf))
    } catch { return $false }
}

$git = Get-Command git -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
$agyCommand = Get-Command agy.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $agyCommand) {
    $agyCommand = Get-Command (Join-Path $env:USERPROFILE '.gemini\bin\agy.exe') -CommandType Application -ErrorAction SilentlyContinue
}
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
        if ($plugins.Count -ne 12) { Stop-Installation '전체 설치에는 플러그인 폴더 12개가 필요합니다. 키트를 다시 받아 주세요.' }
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

    $selectedPlugins = @($selectedPlugins | Sort-Object Name -Unique)
    if ($All -and @($selectedPlugins | Group-Object { $_.Name.Substring(0,2) }).Count -ne 12) {
        Stop-Installation '플러그인 번호가 중복됩니다. 원본 키트를 확인하세요.'
    }
    $catalog = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'marketplace.json') -Encoding UTF8 -Raw | ConvertFrom-Json
    if (@($catalog.plugins).Count -ne 12) { Stop-Installation '플러그인 목록이 불완전합니다. 키트를 다시 받아 주세요.' }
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
        $entry = @($catalog.plugins | Where-Object { $_.name -ceq $manifest.name -and $_.version -ceq $manifest.version })
        if ($entry.Count -ne 1 -or $manifest.name -cnotmatch '^school-') {
            Stop-Installation '선택한 플러그인 이름 또는 버전이 키트 목록과 다릅니다. 원본 키트를 확인하세요.'
        }
        $pluginNames[$manifest.name] = $true
        [pscustomobject]@{ Folder = $plugin; Name = $manifest.name; Version = $manifest.version; Enabled = $true }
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
    $workLabel = '-WorkRoot로 지정한 작업 폴더'
} else {
    $desktop = [Environment]::GetFolderPath('DesktopDirectory')
    if (-not $desktop) {
        Stop-Installation '바탕화면을 찾지 못했습니다. -WorkRoot에 작업 폴더 경로를 넣어 주세요.'
    }
    # 업무 폴더 이름은 연수자료와 같은 Anti_obsidian. 예전 이름(obsidian)으로 이미 쓰고 있으면 그 폴더를 그대로 씁니다.
    $workName = 'Anti_obsidian'
    $oldRoot = Join-Path $desktop 'obsidian'
    if (-not (Test-Path -LiteralPath (Join-Path $desktop $workName)) -and
        (Test-Path -LiteralPath $oldRoot -PathType Container) -and
        @(Get-MissingWorkFiles $oldRoot).Count -eq 0) { $workName = 'obsidian' }
    $WorkRoot = Join-Path $desktop $workName
    $workLabel = "바탕화면\$workName"
}

if (-not $PrepareOnly) {
    if (-not $agyCommand) {
        Stop-Installation '안티그래비티 터미널에서 agy install을 실행하고, 새 PowerShell에서 agy --version을 확인한 뒤 다시 실행하세요.'
    }
    foreach ($plan in $pluginPlans) {
        $check = Invoke-InstallCommand $agyCommand.Source @('plugin','validate',$plan.Folder.FullName,'--strict')
        if ($check.ExitCode -ne 0) {
            Show-InstallCommandFailure $check
            Stop-Installation "$($plan.Name) 사전 검증 실패. 키트 파일과 agy 버전을 확인하세요."
        }
    }
    try { $installedPlugins = @(Read-InstalledPlugins) }
    catch { Stop-Installation '설치 목록을 읽지 못했습니다. agy plugin list --json 상태를 확인하세요.' }
}

$workStep = if ($PrepareOnly) { '[1/2]' } else { '[2/4]' }
Write-Host "$workStep 작업 폴더를 확인합니다. ($workLabel)"
if (Test-Path -LiteralPath $WorkRoot) {
    $missingFiles = @(Get-MissingWorkFiles $WorkRoot)
    if ($missingFiles.Count -gt 0) {
        Stop-Installation "기존 위치는 그대로 두었습니다. ($workLabel) 업무 폴더에 $($missingFiles -join ', ') 파일이 있는지 확인하거나 -WorkRoot로 다른 폴더를 지정해 주세요."
    }
    Write-Host '기존 작업 폴더를 사용합니다.'
    if (($WorkRepoUrl.TrimEnd('/') -replace '\.git$', '') -eq 'https://github.com/workcalmkite-hue/neis-automation-kit' -and
        ($PrepareOnly -or $All -or -not $Only -or '40' -in $requestedNumbers)) {
        if (Install-WorkUpdate $WorkRoot (Join-Path $PSScriptRoot 'work-update')) {
            Write-Host '출장·품의 등 추가 기능을 확인했습니다.'
        } elseif (-not $git -or -not (Install-ClickConfirmation $WorkRoot $git.Source (Join-Path $PSScriptRoot 'widget-update'))) {
            Write-Warning '바로가기 위젯 버전이 다르거나 Git이 없어 실행 확인을 적용하지 못했습니다. 기존 파일을 유지합니다.'
        } elseif (Test-Path -LiteralPath (Join-Path $WorkRoot 'widget\widget_connection.py') -PathType Leaf) {
            $assets = Join-Path $PSScriptRoot 'widget-update'
            if (-not (Install-WidgetMode $WorkRoot $git.Source $assets) -or
                -not (Install-WidgetFold $WorkRoot $git.Source $assets)) {
                Write-Warning '기존 접속 모드나 위젯 버전이 달라 접기 기능을 적용하지 못했습니다.'
            }
        }
        if (-not (Test-Path -LiteralPath (Join-Path $WorkRoot 'main_chuljang.py') -PathType Leaf)) {
            Write-Warning '업무 폴더에 고친 파일이 있거나 버전이 달라 출장·품의 등 추가 기능을 넣지 않았습니다. 새 폴더를 -WorkRoot로 지정하면 전체 기능을 받을 수 있습니다.'
        }
    }
} else {
    if ($WorkRepoUrl -notmatch '^https://[a-zA-Z0-9.-]+/[\w./-]+$') {
        Stop-Installation '인증정보가 없는 HTTPS 업무 코드 저장소 주소를 -WorkRepoUrl에 넣어 주세요.'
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
            } elseif (($WorkRepoUrl.TrimEnd('/') -replace '\.git$', '') -eq 'https://github.com/workcalmkite-hue/neis-automation-kit' -and
                      -not (Install-StageUpdate $stage $git.Source (Join-Path $PSScriptRoot 'work-update'))) {
                $workError = '받은 업무 폴더에 추가 기능을 적용할 수 없습니다. 새 작업 폴더를 만들지 않았습니다. 키트를 다시 받아 주세요.'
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

# Only attach to the supported shortcut build after all UI patches are present.
if (($WorkRepoUrl.TrimEnd('/') -replace '\.git$', '') -eq 'https://github.com/workcalmkite-hue/neis-automation-kit' -and
    ($PrepareOnly -or $All -or -not $Only -or '40' -in $requestedNumbers)) {
    $desktopTools = Join-Path $PSScriptRoot 'plugins\40-위젯\desktop'
    $shortcutFile = Join-Path $WorkRoot 'widget\바로가기위젯.pyw'
    if (Test-Path -LiteralPath $shortcutFile -PathType Leaf) {
        try { & (Join-Path $desktopTools 'enable.ps1') -Entry $shortcutFile -Kind shortcut }
        catch { Write-Warning '바로가기 위젯의 자동 업데이트를 준비하지 못했습니다. 기존 기능은 유지됩니다.' }
    }
}

$pythonStep = if ($PrepareOnly) { '[2/2]' } else { '[3/4]' }
Write-Host "$pythonStep 파이썬 가상환경(.venv)과 필요한 부품을 준비합니다. 몇 분 걸릴 수 있습니다."
$setupPath = Join-Path $WorkRoot 'setup.ps1'
$windowsPowerShell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$setup = Invoke-InstallCommand $windowsPowerShell @('-NoProfile', '-NonInteractive', '-File', $setupPath, '-Widget')
if ($setup.ExitCode -ne 0) {
    Show-InstallCommandFailure $setup
    $detail = $setup.Output -join [Environment]::NewLine
    $nextStep = switch -Regex ($detail) {
        '파이썬을 자동으로 깔지 못했습니다' { 'Python 3.10 이상을 설치하고 새 PowerShell에서 설치를 다시 실행하세요.'; break }
        '\.venv 폴더가 너무 낮은 파이썬|가상환경 만들기 에 실패' { '작업 폴더의 쓰기 권한을 확인하고 .venv가 있으면 이름을 바꾼 뒤 설치를 다시 실행하세요.'; break }
        '패키지 설치 에 실패|브라우저 제어 도구 설치 에 실패' { '인터넷 연결과 패키지·Chromium 다운로드 접근이 가능한지 확인한 뒤 설치를 다시 실행하세요.'; break }
        default { '업무 폴더의 setup.ps1 실행 권한과 Python 설치를 확인하세요. 플러그인 설치는 중단했습니다.' }
    }
    Stop-Installation $nextStep
}

$pythonPath = Join-Path $WorkRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath -PathType Leaf) -or
    (Invoke-InstallCommand $pythonPath @('-X','utf8','-c','import sys;sys.exit(sys.version_info < (3,10))')).ExitCode -ne 0) {
    Stop-Installation '가상환경 Python 3.10 이상을 확인할 수 없습니다. Python과 작업 폴더 권한을 확인하고 -PrepareOnly로 다시 준비하세요.'
}

if ($PrepareOnly) {
    Write-Host "작업 폴더와 파이썬을 준비했습니다. ($workLabel)"
    return
}

Write-Host '[4/4] 선택한 학교업무 플러그인을 설치합니다.'
foreach ($plan in $pluginPlans) {
    $plugin = $plan.Folder
    try { $installedPlugins = @(Read-InstalledPlugins) }
    catch { Stop-Installation '설치 목록 재확인 실패. 앞서 설치된 항목은 유지됩니다. /기능에서 상태를 확인하세요.' }
    $existing = @($installedPlugins | Where-Object { $_.name -eq $plan.Name })
    if ($existing.Count -gt 1) {
        Stop-Installation "$($plugin.Name)의 기존 버전이 여러 개 있습니다. 안티그래비티에서 설치 목록을 확인해 주세요."
    }

    $installArguments = @('plugin', 'install', $plugin.FullName)
    if ($existing.Count -eq 0) {
        Write-Host "$($plugin.Name) 플러그인을 설치합니다."
        $result = Invoke-InstallCommand $agyCommand.Source $installArguments
        if ($result.ExitCode -ne 0 -or -not (Test-Registration $plan)) {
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
        $expectedPath = Join-Path $env:USERPROFILE ('.gemini\config\plugins\' + $plan.Name)
        if (-not $installedFolder.PSIsContainer -or $installedFolder.FullName -ne $expectedPath -or
            ($installedFolder.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
            (Get-ChildItem -LiteralPath $installedFolder.FullName -Force -Recurse -Attributes ReparsePoint)) {
            throw '기존 플러그인 폴더가 필요합니다.'
        }
        $original = Get-Content -LiteralPath (Join-Path $installedFolder.FullName 'plugin.json') -Encoding UTF8 -Raw | ConvertFrom-Json
        if ($original.name -ne $plan.Name -or $original.version -ne $existing[0].version) { throw '기존 등록 불일치' }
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
    Write-Host "복구용 사본 위치 $backupLabel"
    try {
        $removed = Invoke-InstallCommand $agyCommand.Source @('plugin', 'uninstall', $installedName)
        if ($removed.ExitCode -ne 0) {
            Show-InstallCommandFailure $removed
            $remaining = @(Read-InstalledPlugins | Where-Object { $_.name -eq $plan.Name })
            if ($remaining.Count -gt 0) { throw '기존 항목 제거 실패' }
            # 종료 코드와 달리 제거된 경우 새 설치를 진행하지 않고 복구한다.
            $result = $removed
        } else {
            $result = Invoke-InstallCommand $agyCommand.Source $installArguments
        }
        if ($result.ExitCode -eq 0 -and (Test-Registration $plan)) {
            Remove-Item -LiteralPath $backupRoot -Recurse -Force -ErrorAction SilentlyContinue
            continue
        }
    } catch {
        Stop-Installation "$($plugin.Name) 제거 상태를 확인하세요. 백업은 $backupLabel 에 보존했습니다."
    }

    Show-InstallCommandFailure $result
    Write-Warning "$($plugin.Name) 재설치에 실패해 기존 버전을 복구합니다."
    try {
        # 설치 도중 등록된 항목이 있으면 정리한 뒤 백업한 버전을 다시 등록합니다.
        $currentPlugins = @(Read-InstalledPlugins | Where-Object { $_.name -eq $plan.Name })
        if ($currentPlugins.Count -gt 1) { throw '중복 등록' }
        foreach ($current in $currentPlugins) {
            if ($current.path -ne $installedFolder.FullName) { throw '등록 경로 변경' }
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
        if (-not $existing[0].enabled) {
            $disabled = Invoke-InstallCommand $agyCommand.Source @('plugin','disable',$plan.Name)
            if ($disabled.ExitCode -ne 0) { throw '기존 비활성 상태 복구 실패' }
        }
        if (-not (Test-Registration $existing[0])) { throw '복구 검증 실패' }
    } catch {
        Stop-Installation "$($plugin.Name)의 기존 버전을 자동으로 복구하지 못했습니다. 파일 탐색기 주소창에 $backupLabel 을 입력하면 백업을 열 수 있습니다."
    }
    Remove-Item -LiteralPath $backupRoot -Recurse -Force -ErrorAction SilentlyContinue
    Stop-Installation "$($plugin.Name) 재설치에 실패했지만 기존 버전을 복구했습니다."
}

if (-not $pluginNames.ContainsKey('school-basic')) {
    Write-Host '선택 설치에서는 00-기본을 별도로 설치해야 /점검과 개인정보 훅을 쓸 수 있습니다. 기본 설치는 .\install.ps1 입니다.'
}
Write-Host "안티그래비티에서 작업 폴더를 열고 앱을 재시작한 다음 00-기본이 켜져 있으면 /점검을 입력해 보세요. ($workLabel)"
Write-Host '인증서 선택, 깃허브 로그인, 구글 동의는 해당 기능을 처음 쓸 때 선생님이 직접 진행하세요.'
