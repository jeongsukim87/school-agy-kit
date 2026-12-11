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

function Invoke-IndexGit {
    param([string]$Executable, [string[]]$GitArguments)

    # Windows PowerShell 5.1은 Git의 경고도 오류 레코드로 변환한다.
    $ErrorActionPreference = 'Continue'
    $lines = @(& $Executable @GitArguments 2>$null)
    [pscustomobject]@{ ExitCode = $LASTEXITCODE; Lines = $lines }
}


try {
    $context = [Console]::In.ReadToEnd() | ConvertFrom-Json
    $command = [string]$context.toolCall.args.CommandLine

    # 훅의 matcher는 도구 이름만 비교하므로 여기서 Git 하위 명령을 확인한다.
    $value = '"[^"]*"|''[^'']*''|[^\s;&|]+'
    $gitCommandPattern = '(?ix)
        (?:^|[;&|(\r\n]) \s* (?:&\s*)?
        (?:
            "(?:[^"\r\n]*[\\/])?git(?:\.exe)?" |
            ''(?:[^''\r\n]*[\\/])?git(?:\.exe)?'' |
            (?:[^\s;&|()"''\r\n]*[\\/])?git(?:\.exe)?
        ) \s+
        (?:
            (?: (?-i:-C) \s+ (?<directory>' + $value + ') |
                (?-i:-c) \s+ (?:' + $value + ') |
                --(?:git-dir|work-tree|namespace|config-env)(?:=|\s+)(?:' + $value + ') |
                --[\w-]+ )
            \s+
        )*
        ["'']?(?:commit|push)(?=$|[\s;&|)"''])'
    $gitCommands = [regex]::Matches($command, $gitCommandPattern)
    if ($gitCommands.Count -eq 0) {
        Write-Decision 'allow'
        exit 0
    }

    $git = Get-Command -Name git -CommandType Application | Select-Object -First 1
    $namePattern = 'token|credential|secret|\.env|출결|명렬|학생|명단|\.csv|\.xlsx|teacher_config|oauth_client'
    $phonePattern = '010-[0-9]{4}-[0-9]{4}'
    $blocked = [System.Collections.Generic.List[string]]::new()

    foreach ($gitCommand in $gitCommands) {
        if ($gitCommand.Value -match '--(?:git-dir|work-tree|namespace|config-env)(?:=|\s)' -or
            $command -match '(?i)\bGIT_(?:INDEX_FILE|DIR|WORK_TREE|COMMON_DIR)\b') {
            Write-Decision 'deny' '별도 Git 위치나 인덱스를 지정한 명령은 개인정보 검사를 마칠 수 없어 멈췄습니다.'
            exit 0
        }

        # cwd는 도구가 실행될 작업 폴더다. 훅 프로세스는 플러그인 폴더에서 실행된다.
        $gitArgs = @('--no-optional-locks', '-c', 'core.quotepath=false', '-C', [string]$context.cwd)
        foreach ($directory in $gitCommand.Groups['directory'].Captures) {
            $gitArgs += @('-C', $directory.Value.Trim('"', "'"))
        }

        $location = Invoke-IndexGit $git.Source ($gitArgs + @('rev-parse', '--show-toplevel'))
        if ($location.ExitCode -ne 0 -or $location.Lines.Count -ne 1) { throw 'Git repository unavailable' }
        $gitArgs = @('--no-optional-locks', '-c', 'core.quotepath=false', '-C', $location.Lines[0])

        $stagedOutput = Invoke-IndexGit $git.Source ($gitArgs + @('diff', '--cached', '--name-only', '-z', '--'))
        if ($stagedOutput.ExitCode -ne 0) { throw 'Git index unavailable' }
        $staged = @(($stagedOutput.Lines -join [char]10).Split([char]0) | Where-Object { $_ })
        if ($staged.Count -eq 0) { continue }

        $phoneOutput = Invoke-IndexGit $git.Source ($gitArgs + @('grep', '--cached', '-l', '-z', '-E', '-e', $phonePattern, '--'))
        if ($phoneOutput.ExitCode -notin @(0, 1)) { throw 'Git content unavailable' }
        $phoneFiles = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::Ordinal)
        foreach ($file in ($phoneOutput.Lines -join [char]10).Split([char]0)) {
            if ($file) { [void]$phoneFiles.Add($file) }
        }

        foreach ($file in $staged) {
            $label = $file -replace '[\x00-\x1f\x7f]', ' '
            if ($file -match $namePattern) { $blocked.Add("파일 이름에 개인정보 관련 표현: $label") }
            if ($phoneFiles.Contains($file)) { $blocked.Add("전화번호 모양 발견: $label") }
        }
    }

    if ($blocked.Count -gt 0) {
        $details = ($blocked | Select-Object -Unique) -join ', '
        Write-Decision 'deny' "개인정보 검사에서 멈췄습니다. $details"
    }
    else {
        Write-Decision 'allow'
    }
}
catch {
    Write-Decision 'deny' '개인정보 검사를 완료하지 못해 멈췄습니다. 작업 폴더와 Git 상태를 확인해 주세요.'
}
