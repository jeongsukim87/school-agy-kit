$ErrorActionPreference = 'Stop'
$utf8 = [System.Text.UTF8Encoding]::new($false)
[Console]::InputEncoding = $utf8
[Console]::OutputEncoding = $utf8

function Write-Decision {
    param([string]$Decision, [string]$Reason)

    $response = @{ decision = $Decision }
    if ($Reason) { $response.reason = $Reason }
    Write-Output (ConvertTo-Json -InputObject $response -Compress)
}

function Read-Git {
    param([string[]]$Arguments, [int[]]$ValidExitCodes = @(0))

    # Windows PowerShell 5.1 treats redirected native stderr as error records.
    $ErrorActionPreference = 'Continue'
    $lines = @(& $git.Source @gitArgs @Arguments 2>$null)
    $exitCode = $LASTEXITCODE
    if ($exitCode -notin $ValidExitCodes) { throw 'Git inspection failed' }
    [pscustomobject]@{ ExitCode = $exitCode; Lines = $lines }
}

function Read-GitPaths {
    param([string[]]$Arguments, [int[]]$ValidExitCodes = @(0))

    $result = Read-Git $Arguments $ValidExitCodes
    ($result.Lines -join [char]10).Split([char]0) | Where-Object { $_ }
}

try {
    $context = [Console]::In.ReadToEnd() | ConvertFrom-Json
    $command = [string]$context.toolCall.args.CommandLine
    $value = '"[^"]*"|''[^'']*''|[^\s;&|]+'
    $gitCommandPattern = '(?ix)
        (?:^|[;&|(\r\n]) \s* (?:&\s*)?
        (?:
            "(?:[^"\r\n]*[\\/])?git(?:\.exe)?" |
            ''(?:[^''\r\n]*[\\/])?git(?:\.exe)?'' |
            (?:[^\s;&|()"\r\n]*[\\/])?git(?:\.exe)?
        ) \s+
        (?:
            (?: (?-i:-C) \s+ (?<directory>' + $value + ') |
                (?-i:-c) \s+ (?<config>' + $value + ') |
                --(?:git-dir|work-tree|namespace|config-env)(?:=|\s+)(?:' + $value + ') |
                --[\w-]+ )
            \s+
        )*
        ["'']?(?<verb>commit|push)(?=$|[\s;&|)"''])'
    $gitCommand = [regex]::Match($command, $gitCommandPattern)
    if (-not $gitCommand.Success) {
        Write-Decision 'allow'
        exit 0
    }

    $tokens = $null
    $parseErrors = $null
    $syntax = [System.Management.Automation.Language.Parser]::ParseInput($command, [ref]$tokens, [ref]$parseErrors)
    $statements = $syntax.EndBlock.Statements
    if ($parseErrors.Count -ne 0 -or $gitCommand.Index -ne 0 -or $statements.Count -ne 1 -or
        $statements[0] -isnot [System.Management.Automation.Language.PipelineAst] -or
        $statements[0].PipelineElements.Count -ne 1 -or
        $statements[0].PipelineElements[0] -isnot [System.Management.Automation.Language.CommandAst] -or
        $gitCommand.Value -match '--(?:git-dir|work-tree|namespace|config-env)(?:=|\s)' -or
        $command -match '(?i)\bGIT_(?:INDEX_FILE|DIR|WORK_TREE|COMMON_DIR)\b') {
        Write-Decision 'deny' '저장소를 확인할 수 있도록 커밋이나 푸시를 별도 Git 명령 한 줄로 실행해 주세요.'
        exit 0
    }

    foreach ($setting in $gitCommand.Groups['config'].Captures) {
        if ($setting.Value.Trim('"', "'") -ne 'core.quotepath=false') {
            Write-Decision 'deny' '별도 Git 설정 값을 적용하면 개인정보 검사를 완료할 수 없습니다.'
            exit 0
        }
    }

    $cwd = [string]$context.cwd
    if (-not [IO.Path]::IsPathRooted($cwd)) { throw 'Tool working directory unavailable' }
    $git = Get-Command -Name git -CommandType Application | Select-Object -First 1
    $gitArgs = @('--no-optional-locks', '--no-replace-objects', '-c', 'core.quotepath=false', '-C', $cwd)
    foreach ($directory in $gitCommand.Groups['directory'].Captures) {
        $path = $directory.Value.Trim('"', "'")
        if ($path -match '[\x60$]') { throw 'Git directory is not literal' }
        $gitArgs += @('-C', $path)
    }

    $root = Read-Git @('rev-parse', '--show-toplevel')
    if ($root.Lines.Count -ne 1) { throw 'Git repository unavailable' }
    $gitArgs = @('--no-optional-locks', '--no-replace-objects', '-c', 'core.quotepath=false', '-C', $root.Lines[0])
    $namePattern = 'token|credential|secret|\.env|출결|명렬|학생|명단|\.csv$|\.xlsx$|teacher_config|oauth_client'
    $phonePattern = '010[-.[:space:]]?[0-9]{4}[-.[:space:]]?[0-9]{4}'
    $approvedPaths = @(
        '.claude/skills/출결등록/SKILL.md',
        'docs/지시서/1_나이스-학생출결.md',
        'plugins/12-나이스출결/README.md',
        'plugins/12-나이스출결/plugin.json',
        'plugins/12-나이스출결/mcp_config.json',
        'plugins/12-나이스출결/skills/나이스출결/SKILL.md',
        'plugins/12-나이스출결/skills/출결등록/SKILL.md',
        'plugins/12-나이스출결/skills/월마감/SKILL.md'
    )

    $staged = @(Read-GitPaths @('diff', '--cached', '--name-only', '--no-renames', '--diff-filter=ACMRT', '-z', '--'))
    $unstaged = @(Read-GitPaths @('diff', '--name-only', '--no-renames', '--diff-filter=ACMRT', '-z', '--'))
    $head = Read-Git @('rev-parse', '--verify', '--quiet', 'HEAD') @(0, 1)
    $tracked = @()
    if ($head.ExitCode -eq 0) {
        $tracked = @(Read-GitPaths @('diff', 'HEAD', '--name-only', '--no-renames', '--diff-filter=ACMRT', '-z', '--'))
    }

    $pushing = $gitCommand.Groups['verb'].Value -eq 'push'
    $outgoing = @()
    $historyWithPhone = @()
    if ($pushing) {
        # Include commits whose changes have disappeared from the working tree.
        $revisions = @('--branches', '--tags')
        if ($head.ExitCode -eq 0) { $revisions += 'HEAD' }
        $revisions += @('--not', '--remotes', '--')
        $log = @('log', '-m', '--format=', '--name-only', '--no-renames', '--no-ext-diff', '--no-textconv', '-z')
        $outgoing = @(Read-GitPaths ($log + @('--diff-filter=ACMRT') + $revisions))
        $historyWithPhone = @(Read-GitPaths ($log + @('-G', $phonePattern) + $revisions))
    }

    foreach ($file in ($staged + $unstaged + $tracked + $outgoing)) {
        if (($file -match $namePattern -and $file -cnotin $approvedPaths) -or $file -match $phonePattern) {
            Write-Decision 'deny' '개인정보 검사에서 민감한 파일 이름을 발견했습니다. 경로와 파일 이름은 공유하지 않습니다.'
            exit 0
        }
    }

    $search = @('grep', '-I', '-l', '-z', '-E', '-e', $phonePattern, '--')
    $phoneFound = $false
    if ($staged.Count -gt 0) {
        $indexPhones = @(Read-GitPaths (@('grep', '--cached') + $search[1..($search.Count - 1)]) @(0, 1))
        $phoneFound = @($indexPhones | Where-Object { $_ -cin $staged }).Count -gt 0
    }
    if (-not $phoneFound -and $unstaged.Count -gt 0) {
        $worktreePhones = @(Read-GitPaths $search @(0, 1))
        $phoneFound = @($worktreePhones | Where-Object { $_ -cin $unstaged }).Count -gt 0
    }
    if ($phoneFound -or $historyWithPhone.Count -gt 0) {
        Write-Decision 'deny' '개인정보 검사에서 전화번호 형태를 발견했습니다. 연락처와 파일 이름은 공유하지 않습니다.'
    }
    elseif ($pushing) {
        Write-Decision 'force_ask' '로컬 원격 추적 정보로는 실제 푸시 범위를 확정할 수 없습니다. 원격·브랜치·커밋을 가려 미리 보여 주고 선생님의 «예» 확인을 받아 주세요.'
    }
    else {
        Write-Decision 'allow'
    }
}
catch {
    Write-Decision 'deny' '개인정보 검사를 완료하지 못해 멈췄습니다. 작업 폴더와 Git 상태를 확인해 주세요.'
}
