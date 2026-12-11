#requires -Version 5.1
[CmdletBinding(DefaultParameterSetName = 'Default')]
param(
    [string]$WorkRepoUrl = 'https://github.com/workcalmkite-hue/neis-automation-kit',

    [Parameter(Mandatory = $true, ParameterSetName = 'All')]
    [switch]$All,

    [Parameter(Mandatory = $true, ParameterSetName = 'Only')]
    [ValidateRange(0, 99)]
    [int[]]$Only
)

$ErrorActionPreference = 'Stop'

# 선택한 번호를 작업 폴더나 설치 상태를 바꾸기 전에 확인합니다.
$pluginRoot = Join-Path $PSScriptRoot 'plugins'
$plugins = @(Get-ChildItem -LiteralPath $pluginRoot -Directory |
    Where-Object { $_.Name -match '^\d{2}-' } |
    Sort-Object Name)

if ($All) {
    $selectedPlugins = $plugins
} elseif ($PSCmdlet.ParameterSetName -eq 'Only') {
    $selectedPlugins = foreach ($number in ($Only | Select-Object -Unique)) {
        $prefix = '{0:D2}-' -f $number
        $matchingPlugins = @($plugins | Where-Object { $_.Name.StartsWith($prefix) })
        if ($matchingPlugins.Count -ne 1) {
            throw "플러그인 번호 $number 에 해당하는 폴더가 하나여야 합니다."
        }
        $matchingPlugins[0]
    }
} else {
    $selectedPlugins = @($plugins | Where-Object { $_.Name -eq '00-기본' })
}

if (-not $selectedPlugins) {
    throw '설치할 플러그인을 찾지 못했습니다.'
}

Write-Host '[1/4] 바탕화면의 작업 폴더를 확인합니다.'
$desktop = [Environment]::GetFolderPath('DesktopDirectory')
$workRoot = Join-Path $desktop 'obsidian'
if (-not (Test-Path -LiteralPath $workRoot)) {
    if ([string]::IsNullOrWhiteSpace($WorkRepoUrl) ) {
        throw '강사가 알려 준 업무 코드 저장소 주소를 -WorkRepoUrl 에 넣어 주세요.'
    }
    $git = Get-Command git -CommandType Application -ErrorAction SilentlyContinue
    if (-not $git) {
        throw 'Git을 설치하고 새 PowerShell 창에서 다시 실행해 주세요.'
    }
    & $git.Source clone -- $WorkRepoUrl $workRoot
    if ($LASTEXITCODE -ne 0) {
        throw '작업 폴더를 받지 못했습니다. 저장소 주소와 접근 권한을 확인해 주세요.'
    }
} else {
    Write-Host "기존 작업 폴더를 사용합니다. ($workRoot)"
}

Write-Host '[2/4] 파이썬 가상환경(.venv)을 만들고 필요한 부품을 설치합니다.'
$setupPath = Join-Path $workRoot 'setup.ps1'
$requirementsPath = Join-Path $workRoot 'requirements.txt'
if (-not (Test-Path -LiteralPath $setupPath -PathType Leaf) -or
    -not (Test-Path -LiteralPath $requirementsPath -PathType Leaf)) {
    throw '작업 폴더에서 setup.ps1 또는 requirements.txt를 찾을 수 없습니다. 업무 코드 저장소를 확인해 주세요.'
}

# 원본 설치기가 파이썬 준비, .venv 생성, requirements.txt와 Playwright 설치를 맡습니다.
# -Widget은 설치 뒤에 표시되는 원본의 설정 마법사 안내를 생략합니다.
$windowsPowerShell = Join-Path $PSHOME 'powershell.exe'
& $windowsPowerShell -NoProfile -File $setupPath -Widget
if ($LASTEXITCODE -ne 0) {
    throw '파이썬 또는 부품 설치를 완료하지 못했습니다. 위 설치 메시지를 확인해 주세요.'
}

Write-Host '[3/4] 안티그래비티 명령(agy)을 확인합니다.'
$agyCommand = Get-Command agy -CommandType Application,ExternalScript -ErrorAction SilentlyContinue
if (-not $agyCommand) {
    Write-Warning '이 창의 PATH에서 agy를 찾지 못했습니다.'
    Write-Host '안티그래비티 터미널에서 agy install 을 실행한 뒤, 새 PowerShell 창에서 이 스크립트를 다시 실행하세요.'
    $agyPath = Join-Path $env:USERPROFILE '.gemini\bin\agy.exe'
    if (Test-Path -LiteralPath $agyPath -PathType Leaf) {
        Write-Host ('이 PowerShell에서 등록하려면 & "{0}" install 을 실행하세요.' -f $agyPath)
    }
    throw 'agy 등록 후 플러그인 설치를 다시 진행해 주세요.'
}

Write-Host '[4/4] 선택한 학교업무 플러그인을 설치합니다.'
$installedJson = & $agyCommand.Source plugin list --json
if ($LASTEXITCODE -ne 0) {
    throw '설치된 플러그인 목록을 읽지 못했습니다.'
}
$installedPlugins = ($installedJson -join "`n") | ConvertFrom-Json

foreach ($plugin in $selectedPlugins) {
    $manifestPath = Join-Path $plugin.FullName 'plugin.json'
    $manifest = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $installedPlugin = $installedPlugins | Where-Object { $_.name -eq $manifest.name }
    foreach ($existing in $installedPlugin) {
        # 설정은 설치 폴더 이름을 기준으로 구분합니다.
        $installedName = Split-Path -Path $existing.path -Leaf
        Write-Host "$($plugin.Name) 기존 버전을 제거합니다."
        & $agyCommand.Source plugin uninstall $installedName
        if ($LASTEXITCODE -ne 0) {
            throw "$($plugin.Name) 기존 버전을 제거하지 못했습니다."
        }
    }

    Write-Host "$($plugin.Name) 플러그인을 설치합니다."
    & $agyCommand.Source plugin install $plugin.FullName
    if ($LASTEXITCODE -ne 0) {
        throw "$($plugin.Name) 설치를 완료하지 못했습니다."
    }
}

Write-Host '바탕화면의 obsidian 작업 폴더를 안티그래비티에서 열고 /점검 을 입력해 보세요.'
