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
    $global:LASTEXITCODE = -1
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

$phonePattern = '(01[016789]|[+]82[-. ]?1[016789])[-. ]?[0-9]{3,4}[-. ]?[0-9]{4}|[[:alnum:]_.%+-]+@[[:alnum:].-]+[.][[:alpha:]]{2,}|[0-9]{6}-[1-4][0-9]{6}|github_pat_[[:alnum:]_]+|gh[pousr]_[[:alnum:]]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----'
$filePattern = $phonePattern.Replace('[[:alnum:]', '[a-zA-Z0-9').Replace('[[:alpha:]]','[a-zA-Z]')
# 키트 원본에 적힌 예시 값만 정확히 같을 때 넘어간다.
$samples = @('010-1234-5678','010-0000-0000','01012345678','holiday@group.v.calendar.google.com')

function Test-Sensitive {
    param([string]$Text)
    foreach ($m in [regex]::Matches($Text, $filePattern, 'IgnoreCase')) {
        if ($m.Value -cnotin $samples) { return $true }
        # 예시 번호 뒤에 숫자가 이어지면 예시가 아니다.
        $next = $m.Index + $m.Length
        if (($next -lt $Text.Length -and [char]::IsDigit($Text[$next])) -or ($m.Index -gt 0 -and [char]::IsDigit($Text[$m.Index-1]))) { return $true }
    }
    return $false
}

function Test-GitContent {
    param([string[]]$Source, [string[]]$Files)
    for ($i = 0; $i -lt $Files.Count; $i += 32) {
        $end = [Math]::Min($i + 31, $Files.Count - 1)
        $found = Read-Git (@('--literal-pathspecs','grep','-a','-h','-E','-e',$phonePattern) + $Source + @('--') + $Files[$i..$end]) @(0,1)
        foreach ($line in $found.Lines) { if (Test-Sensitive $line) { return $true } }
    }
    return $false
}

try {
    $context = [Console]::In.ReadToEnd() | ConvertFrom-Json
    $command = $context.toolCall.args.CommandLine
    if ($command -isnot [string] -or [string]::IsNullOrWhiteSpace($command)) { throw 'Missing command' }
    $command = $command.Trim()
    # 깃허브 조회와 수업용 홈페이지 켜기는 정해진 모양만 허용한다. 업무 저장소는 홈페이지로 켜지 않는다.
    $gh = '(?i)^(?:&\s*)?(?:"[^"$\x60\r\n]*[\\/]gh\.exe"|gh(?:\.exe)?)\s+api\s+'
    $jq = '(?:\s+(?:--jq|-q)\s+(?:''[^''$\x60;&|<>\r\n]*''|"[^"$\x60;&|<>\r\n]*"|\.[\w.,]+))?$'
    $repo = '"?repos/[\w.-]+/(?!teacher-workspace)[\w.-]+'
    if ($command -match ($gh + 'user' + $jq) -or
        $command -match ($gh + $repo + '(?:/pages(?:/builds/latest)?)?"?' + $jq) -or
        $command -match ($gh + '(?:-X|--method)\s+POST\s+' + $repo + '/pages"?\s+-f\s+"?source\[branch\]=main"?\s+-f\s+"?source\[path\]=/"?$')) {
        Write-Decision 'allow'
        exit 0
    }
    # 수업용 웹앱 코드 올리기: 올라갈 파일에서 개인정보를 먼저 찾는다.
    if ($command -match '(?i)^(?:&\s*)?(?:"[^"$\x60\r\n]*[\\/]clasp\.cmd"|clasp(?:\.cmd)?)\s+push(?:\s+(?:-f|--force))?$') {
        $cwd = $context.toolCall.args.Cwd
        if (-not $cwd) { $cwd = $context.toolCall.args.WorkingDirectory }
        if (-not $cwd) { $cwd = $context.cwd }
        if ($cwd -isnot [string] -or $cwd -notmatch '^[A-Za-z]:[\\/]' -or
            -not (Test-Path -LiteralPath (Join-Path $cwd '.clasp.json') -PathType Leaf)) { throw 'Missing project' }
        $settings = [IO.File]::ReadAllText((Join-Path $cwd '.clasp.json')) | ConvertFrom-Json
        if ($settings.rootDir -and $settings.rootDir -notin @('.','./','')) {
            $full = [IO.Path]::GetFullPath((Join-Path $cwd $settings.rootDir)).TrimEnd('\')
            if ($full -ne [IO.Path]::GetFullPath($cwd).TrimEnd('\')) { throw 'Unexpected root' }
        }
        $files = @(Get-ChildItem -LiteralPath $cwd -Recurse -File -Force -ErrorAction Stop |
            Where-Object { $_.Extension -in @('.gs','.js','.ts','.html','.json') -and $_.FullName -notmatch '[\\/]node_modules[\\/]' })
        if ($files.Count -gt 200) { throw 'Too many files' }
        foreach ($file in $files) {
            if (Test-Sensitive ([IO.File]::ReadAllText($file.FullName, $utf8))) {
                Write-Decision 'deny' '올릴 코드에서 연락처·식별번호 또는 열쇠 형태를 발견했습니다. 값과 파일 이름은 공유하지 않습니다.'
                exit 0
            }
        }
        Write-Decision 'allow'
        exit 0
    }
    # 분리된 한 줄만 허용한다. 인용·연결·별칭으로 검사 대상이 달라지면 중단한다.
    $plain = $command -replace '[\x60^"''\r\n]', ''
    if ($plain -match '(?i)\bgh(?:\.exe)?\b.*--push|\bgh(?:\.exe)?\s+(?:api|release\s+upload|gist\s+create)\b|\bsend-pack\b|\bGIT_(?:INDEX_FILE|DIR|WORK_TREE|COMMON_DIR|CONFIG\w*)\b') {
        throw 'Unsupported command'
    }
    $prefix = '(?i)^(?:&\s*)?(?:"(?:[^"$\x60\r\n]*[\\/])?git(?:\.exe)?"|''(?:[^''\r\n]*[\\/])?git(?:\.exe)?''|(?:[^\s;&|()"'']*[\\/])?git(?:\.exe)?)\s+'
    $single = $prefix + '(?:(?-i:-c)\s+core\.quotepath=false\s+)?'
    $readOnly = '(?:status|diff|ls-files|check-ignore|log|show|rev-parse|ls-remote|fetch|pull|remote|branch|init|config|add|rm|version|--version)'
    if ($plain -notmatch '(?i)(?<![\w.-])git(?:\.exe)?\b|(?<![\w.-])(?:commit|push)(?![\w-])') {
        Write-Decision 'allow'
        exit 0
    }
    if ($command -match ($single + $readOnly + '(?:\s|$)') -and
        $command -notmatch '[;&|\r\n$\x60<>^]' -and $plain -notmatch '(?i)\b(?:commit|push)\b|\balias\.') {
        Write-Decision 'allow'
        exit 0
    }
    # Git 이 깔렸는지 보거나 공식 설치 도구로 까는 한 줄은 저장소를 건드리지 않는다.
    if ($command -notmatch '[;&|\r\n\x60<>^()]' -and $command -match ('(?i)^(?:(?:Get-Command|where\.exe|Test-Path)(?:\s+-(?:Name|LiteralPath|Path))?\s+' +
        '(?:"[^"]*\bgit(?:\.exe)?"|''[^'']*\bgit(?:\.exe)?''|[\w:\\/.-]*\bgit(?:\.exe)?)(?:\s+-ErrorAction\s+SilentlyContinue)?|' +
        'winget\s+install\s+-e\s+--id\s+Git\.Git(?:\s+--source\s+winget|\s+--accept-source-agreements|\s+--accept-package-agreements)*)$')) {
        Write-Decision 'allow'
        exit 0
    }
    # 공개 깃허브 저장소를 내려받기, 깃 위치를 변수에 담거나 이 창에서만 경로에 더하기. 모두 정해진 모양의 한 줄만.
    $clone = '(?i)^(?:&\s*)?(?:git(?:\.exe)?|"[A-Za-z]:\\[^"$\x60;&|<>\r\n]*\\git\.exe")[ \t]+clone[ \t]+(["'']?)https://github\.com/[\w-]+/[\w.-]+/?\1' +
        '(?:[ \t]+(?:"(?!-)[^"$\x60;&|<>\r\n]+"|''(?!-)[^''$\x60;&|<>\r\n]+''|(?!-)[\w.:\\/-]+))?$'
    $gitPath = '(?i)^\$env:PATH[ \t]*=[ \t]*(["''])[A-Za-z]:\\(?:Program Files(?: \(x86\))?|Users\\[^\\"''$\x60;&|<>\r\n]+\\AppData\\Local\\Programs)\\Git\\(?:cmd|bin);\1[ \t]*\+[ \t]*\$env:PATH$'
    $findGit = '(?i)^\$\w+[ \t]*=[ \t]*Get-Command(?:[ \t]+-Name)?[ \t]+git(?:\.exe)?(?:[ \t]+-ErrorAction[ \t]+SilentlyContinue)?$'
    if ($command -match $clone -or $command -match $gitPath -or $command -match $findGit) {
        Write-Decision 'allow'
        exit 0
    }
    $tokens = $null
    $parseErrors = $null
    $syntax = [System.Management.Automation.Language.Parser]::ParseInput($command, [ref]$tokens, [ref]$parseErrors)
    $commands = @($syntax.FindAll({param($node) $node -is [System.Management.Automation.Language.CommandAst]}, $true))
    # 경로가 명시된 스테이징 취소만 허용한다. 작업 파일 복원이나 브랜치 이동은 제외한다.
    $pathArg = '(?:"(?!-)[^"\r\n]+"|''(?!-)[^''\r\n]+''|(?!-)[\w./\\-]+)'
    $unstage = '(?i)^git(?:\.exe)?[ \t]+(?:reset[ \t]+HEAD[ \t]+--|restore[ \t]+--staged(?:[ \t]+--)?)(?:[ \t]+' + $pathArg + ')+$'
    if ($command -match $unstage -and $command -notmatch '[;&|\r\n\x60$<>^]' -and
        !$parseErrors.Count -and $commands.Count -eq 1 -and !$commands[0].Redirections.Count) {
        Write-Decision 'allow'
        exit 0
    }
    # 새 컴퓨터에서 내 저장소로 기준만 맞추기와, 없는 파일만 꺼내기. 둘 다 있는 파일을 덮어쓰지 않는다.
    $receive = '(?i)^git(?:\.exe)?[ \t]+(?:reset[ \t]+--mixed[ \t]+mine/main|checkout-index[ \t]+(?:-a|--(?:[ \t]+' + $pathArg + ')+))$'
    if ($command -match $receive -and $command -notmatch '[;&|\r\n\x60$<>^]' -and
        !$parseErrors.Count -and $commands.Count -eq 1 -and !$commands[0].Redirections.Count) {
        Write-Decision 'allow'
        exit 0
    }
    $match = [regex]::Match($command, $single + '(?:(?<commit>commit)\s+-m\s+(?:"[^"$\x60\r\n]+"|''[^''\r\n]+'')|push\s+(?<remote>mine|origin)\s+(?<branch>main|antigravity/[A-Za-z0-9._-]+))$')
    if (-not $match.Success -or $parseErrors.Count -or $commands.Count -ne 1 -or
        $command -match '[;&|\r\n\x60$<>^]' -or $commands[0].Redirections.Count) {
        Write-Decision 'deny' 'Git은 작업 폴더에서 한 줄씩 실행하세요. 커밋은 commit -m "요약", 푸시는 push mine main 또는 수업 전용 push origin main만 검사합니다.'
        exit 0
    }
    $cwd = $context.toolCall.args.Cwd
    if (-not $cwd) { $cwd = $context.toolCall.args.WorkingDirectory }
    if (-not $cwd) { $cwd = $context.cwd }
    if (Get-ChildItem Env: | Where-Object { $_.Name -match '^GIT_(INDEX_FILE|DIR|WORK_TREE|COMMON_DIR|CONFIG|CONFIG_PARAMETERS|CONFIG_GLOBAL|CONFIG_SYSTEM|OBJECT_DIRECTORY|ALTERNATE_OBJECT_DIRECTORIES|NAMESPACE)$' }) {
        throw 'Unexpected Git environment'
    }
    if ($cwd -isnot [string] -or $cwd -notmatch '^(?:[A-Za-z]:[\\/]|\\\\)' -or
        -not (Test-Path -LiteralPath $cwd -PathType Container)) { throw 'Missing directory' }
    # 실행 환경이 주입한 안전한 디렉터리 목록은 저장소 선택이나 전송 범위를 바꾸지 않는다.
    if ($env:GIT_CONFIG_COUNT) {
        if ($env:GIT_CONFIG_COUNT -notmatch '^\d{1,3}$') { throw 'Invalid config count' }
        for ($i = 0; $i -lt [int]$env:GIT_CONFIG_COUNT; $i++) {
            if ([Environment]::GetEnvironmentVariable("GIT_CONFIG_KEY_$i") -ne 'safe.directory') {
                throw 'Unexpected config'
            }
        }
    }
    $git = Get-Command -Name git.exe -CommandType Application | Select-Object -First 1
    $exe = $commands[0].GetCommandName()
    if ($exe -notin @('git','git.exe',$git.Source)) { throw 'Unexpected executable' }
    $gitArgs = @('--no-optional-locks', '--no-replace-objects', '-c', 'core.quotepath=false', '-C', $cwd)
    $root = Read-Git @('rev-parse', '--show-toplevel')
    if ($root.Lines.Count -ne 1) { throw 'Git repository unavailable' }
    $gitArgs = @('--no-optional-locks', '--no-replace-objects', '-c', 'core.quotepath=false', '-C', $root.Lines[0])
    $namePattern = 'token|credential|secret|\.env|출결|명렬|학생|명단|\.csv$|\.xlsx$|teacher_config|oauth_client|우리학교_|작업기록|품의.*\.json|결재선.*\.json|verify_result|(?:^|/)(?:출력|캡처|codex-personal|codex-business)/|bokmu_.*\.(?:html|png)|chuljang_.*\.png|usage-widget-accounts|\.(?:xlsm?|ods|hwp[x]?|pdf|pfx|p12|pem|key|zip|log|db|png|jpe?g)$'
    if ($command -match $filePattern) { throw 'Sensitive message' }
    $approvedPaths = @(
        '.claude/skills/출결등록/SKILL.md',
        '.claude/skills/나이스출결/SKILL.md',
        'plugins/30-메신저/skills/명단쪽지/SKILL.md',
        'docs/지시서/1_나이스-학생출결.md',
        'plugins/12-나이스출결/README.md',
        'plugins/12-나이스출결/plugin.json',
        'plugins/12-나이스출결/mcp_config.json',
        'plugins/12-나이스출결/skills/나이스출결/SKILL.md',
        'plugins/12-나이스출결/skills/출결등록/SKILL.md',
        'plugins/12-나이스출결/skills/월마감/SKILL.md',
        'teacher_config.py',
        'oauth_client.example.json',
        '예시_결재선.json',
        'widget/바로가기위젯_출결.pyw',
        'widget/출결_달력.html',
        'widget/출결_엔진.py',
        '출결판/install.ps1',
        '출결판/requirements.txt',
        '출결판/setup.cmd',
        '출결판/만들기.ps1'
    )

    $staged = @(Read-GitPaths @('diff', '--cached', '--name-only', '--no-renames', '--diff-filter=ACMRT', '-z', '--'))
    $unstaged = @(Read-GitPaths @('diff', '--name-only', '--no-renames', '--diff-filter=ACMRT', '-z', '--'))
    $head = Read-Git @('rev-parse', '--verify', '--quiet', 'HEAD') @(0, 1)
    $tracked = @()
    if ($head.ExitCode -eq 0) {
        $tracked = @(Read-GitPaths @('diff', 'HEAD', '--name-only', '--no-renames', '--diff-filter=ACMRT', '-z', '--'))
    }

    $pushing = $match.Groups['remote'].Success
    if (-not $pushing -and -not $staged.Count) {
        $changes = Read-Git @('diff','--cached','--quiet','--') @(0,1)
        if ($changes.ExitCode -eq 0) { throw 'No staged changes' }
    }
    $outgoing = @()
    $historyWithPhone = $false
    if ($pushing) {
        # Include commits whose changes have disappeared from the working tree.
        $remote = $match.Groups['remote'].Value
        $branch = $match.Groups['branch'].Value
        $revisions = @('refs/heads/' + $branch)
        $base = 'refs/remotes/' + $remote + '/' + $branch
        $known = Read-Git @('rev-parse','--verify','--quiet',$base) @(0,1)
        if ($known.ExitCode -eq 0) { $revisions += '^' + $base }
        elseif ($remote -eq 'mine') {
            # 처음 올릴 때는 이미 공개된 키트 원본의 기록을 빼고 선생님이 더한 것만 검사한다.
            $origin = Read-Git @('config','--local','--get-all','remote.origin.url') @(0,1)
            $public = Read-Git @('rev-parse','--verify','--quiet','refs/remotes/origin/main') @(0,1)
            if ($public.ExitCode -eq 0 -and $origin.Lines.Count -eq 1 -and
                $origin.Lines[0] -match '^https://github\.com/workcalmkite-hue/neis-automation-kit(?:\.git)?/?$') {
                $revisions += '^refs/remotes/origin/main'
            }
        }
        $revisions += '--'
        $messages = Read-Git (@('log','--format=%B') + $revisions)
        if (($messages.Lines -join [char]10) -match $filePattern) { throw 'Sensitive commit message' }
        $log = @('log', '--root', '-m', '--format=', '--name-only', '--no-renames', '--no-ext-diff', '--no-textconv', '-z')
        $outgoing = @(Read-GitPaths ($log + @('--diff-filter=ACMRT') + $revisions))
        # -G는 삭제 줄도 선택한다. 실제로 전송되는 각 커밋의 추가 줄만 검사한다.
        # 중간 커밋에 추가하고 나중에 지운 정보도 Git 기록에 남으므로 차단한다.
        $patch = Read-Git (@('log','--root','-m','--format=','--no-renames','--no-ext-diff',
            '--no-textconv','--no-color','--text','--unified=0','-p','-G',$phonePattern) + $revisions)
        $inHunk = $false
        foreach ($line in $patch.Lines) {
            if ($line.StartsWith('diff --git ')) { $inHunk = $false }
            elseif ($line.StartsWith('@@ ')) { $inHunk = $true }
            elseif ($inHunk -and $line.StartsWith('+') -and (Test-Sensitive $line.Substring(1))) {
                $historyWithPhone = $true
                break
            }
        }
        # 작업 폴더 대신 푸시할 브랜치의 최종 변경 파일 전체도 검사한다.
        if (!$historyWithPhone -and $outgoing.Count) {
            $historyWithPhone = Test-GitContent @('refs/heads/' + $branch) $outgoing
        }
    }

    foreach ($file in ($staged + $unstaged + $tracked + $outgoing)) {
        if (($file -match $namePattern -and $file -cnotin $approvedPaths) -or $file -match $filePattern) {
            Write-Decision 'deny' '개인정보 검사에서 민감한 파일 이름을 발견했습니다. 경로와 파일 이름은 공유하지 않습니다.'
            exit 0
        }
    }

    $phoneFound = $false
    if ($staged.Count -gt 0) { $phoneFound = Test-GitContent @('--cached') $staged }
    if (-not $phoneFound -and $unstaged.Count -gt 0) { $phoneFound = Test-GitContent @() $unstaged }
    if ($phoneFound -or $historyWithPhone) {
        Write-Decision 'deny' '개인정보 검사에서 연락처·식별번호 또는 열쇠 형태를 발견했습니다. 연락처와 파일 이름은 공유하지 않습니다.'
    }
    else {
        Write-Decision 'allow'
    }
}
catch {
    Write-Decision 'deny' '개인정보 검사를 완료하지 못해 멈췄습니다. 작업 폴더와 Git 상태를 확인해 주세요.'
}
