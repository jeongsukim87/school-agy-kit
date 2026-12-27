param([ValidateSet('Claude','GPT','Anti')]$service,[ValidatePattern('^[0-9a-f]{32}$')]$id,[switch]$login)
$ErrorActionPreference='Stop'
$base=Join-Path $env:LOCALAPPDATA 'SchoolAIUsage'
$homeDir=Join-Path $base $id
function Read-ClaudeSession {
    if(!(Test-Path -LiteralPath $CredFile -PathType Leaf)){return $null}
    return (Get-Content -LiteralPath $CredFile -Raw -Encoding UTF8 -ErrorAction Stop | ConvertFrom-Json).claudeAiOauth
}
function Test-ClaudeSession($session){
    return ($session.accessToken -and [long]$session.expiresAt -gt [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds())
}
function Invoke-ClaudeRefresh {
    # CLI가 현재 프로필의 갱신과 저장을 담당한다. 계정 정보가 포함된 출력은 버린다.
    $info=New-Object Diagnostics.ProcessStartInfo
    $info.FileName=$exe
    $info.Arguments='-p --no-session-persistence --setting-sources "" --strict-mcp-config --tools ""'
    $info.WorkingDirectory=$base
    $info.UseShellExecute=$false
    $info.CreateNoWindow=$true
    $info.RedirectStandardInput=$true
    $info.RedirectStandardOutput=$true
    $info.RedirectStandardError=$true
    $info.EnvironmentVariables['CLAUDE_CONFIG_DIR']=$homeDir
    foreach($key in 'ANTHROPIC_API_KEY','ANTHROPIC_AUTH_TOKEN','CLAUDE_CODE_OAUTH_TOKEN','CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR','CLAUDE_CODE_USE_BEDROCK','CLAUDE_CODE_USE_VERTEX','CLAUDE_CODE_USE_FOUNDRY'){
        $info.EnvironmentVariables.Remove($key)
    }
    $process=[Diagnostics.Process]::Start($info)
    try{
        # 빈 입력으로 초기화만 수행한다. 종료 코드 대신 저장된 세션을 확인한다.
        $process.StandardInput.WriteLine()
        $process.StandardInput.Close()
        $process.BeginOutputReadLine()
        $process.BeginErrorReadLine()
        # 갱신 토큰 교체 도중 프로세스를 강제 종료하지 않는다.
        [void]$process.WaitForExit(30000)
    }finally{$process.Dispose()}
}
function Update-ClaudeSession($previous){
    # 다른 CLI에서 이미 갱신했다면 새 인증을 그대로 사용한다.
    $current=Read-ClaudeSession
    if((Test-ClaudeSession $current) -and $current.accessToken -cne $previous.accessToken){return $current}
    if(!$current.refreshToken){return $current}
    $stamp=Join-Path $base ("claude-refresh-"+$id+".stamp")
    if((Test-Path -LiteralPath $stamp) -and (Get-Item -LiteralPath $stamp).LastWriteTimeUtc -gt [datetime]::UtcNow.AddMinutes(-2)){
        return $current
    }
    [IO.File]::WriteAllText($stamp,'')
    try {
        Invoke-ClaudeRefresh
        $next=Read-ClaudeSession
        if(Test-ClaudeSession $next){return $next}
    } catch { } # CLI 실패 시 아직 유효한 세션은 계속 사용한다.
    return $current
}
function Get-ClaudeUsage {
    $reason='인증 정보 읽기 실패 · 재시도 예정'
    try {
        $session=Read-ClaudeSession
        $attempted=$false
        if((Test-ClaudeSession $session) -and $session.refreshToken -and
            [long]$session.expiresAt -le [DateTimeOffset]::UtcNow.AddMinutes(5).ToUnixTimeMilliseconds()){
            $session=Update-ClaudeSession $session
        }
        if(!(Test-ClaudeSession $session)){
            if(!$session.refreshToken){return @{Fail='다시 로그인해 주세요'}}
            $reason='인증 갱신 대기 · 5분 후 재시도'
            $attempted=$true
            $session=Update-ClaudeSession $session
            if(!(Test-ClaudeSession $session)){
                if(!$session.refreshToken){return @{Fail='다시 로그인해 주세요'}}
                return @{Fail=$reason}
            }
        }
        for($attempt=0;$attempt -lt 2;$attempt++){
            $reason='통신 실패'
            try{
                $r=Invoke-RestMethod -Uri 'https://api.anthropic.com/api/oauth/usage' -TimeoutSec 10 -UserAgent 'claude-code' -MaximumRedirection 0 -Headers @{Authorization="Bearer $($session.accessToken)";'anthropic-beta'='oauth-2025-04-20'}
                break
            }catch{
                $code=[int]$_.Exception.Response.StatusCode
                if($code -eq 401){
                    if(!$attempted){
                        $reason='인증 갱신 대기 · 5분 후 재시도'
                        $next=Update-ClaudeSession $session
                        if((Test-ClaudeSession $next) -and $next.accessToken -cne $session.accessToken){
                            $session=$next
                            $attempted=$true
                            continue
                        }
                    }
                    if($session.refreshToken){return @{Fail='인증 갱신 대기 · 5분 후 재시도'}}
                    return @{Fail='인증 거절 (401) · 다시 로그인'}
                }
                if($code -eq 403){return @{Fail='접근 거절'}}
                if($code -eq 429){return @{Rest=$true}}
                if($code -ge 500){return @{Fail="서버 오류 $code"}}
                return @{Fail='통신 실패'}
            }
        }
        if ($null -eq $r.five_hour.utilization -and $null -eq $r.seven_day.utilization) { return @{Fail='응답 확인 필요'} }
        $rows = foreach ($k in @(@('five_hour', '5시간'), @('seven_day', '7일'))) {
            $o = $r.($k[0]); if ($null -eq $o.utilization) { continue }; $reset = $null
            if ($o.resets_at) { $reset = [DateTimeOffset]::Parse([string]$o.resets_at) }
            [pscustomobject]@{ Name = $k[1]; Pct = [double]$o.utilization; Reset = $reset }
        }
        return @{ Rows = @($rows); Note = '' }
    } catch {
        return @{Fail=$reason}
    }
}

# ── Codex ─────────────────────────────────────────────────
# Codex 앱이 /status 에 쓰는 것과 같은 주소. 열쇠가 끝났으면(401) 새로 받지 않고 «Codex 앱을 켜면 갱신» 으로 둔다
# — 여기서 새 열쇠를 받아 적으면 켜져 있는 Codex 앱과 엇갈려 로그인이 풀릴 수 있다.
function Get-WindowName($sec) {
    $s = [long]$sec
    if ($s -eq 18000) { return '5시간' }
    if ($s -eq 604800) { return '7일' }
    if ($s -ge 86400) { return ('{0}일' -f [Math]::Round($s / 86400)) }
    return ('{0}시간' -f [Math]::Round($s / 3600))
}

function Get-CodexAccountType($plan) {
    switch ($plan) {
        { $_ -in 'team', 'business' } { return 'business' }
        { $_ -in 'free', 'go', 'plus', 'pro', 'prolite', 'pro_lite' } { return 'personal' }
    }
}

function Get-CodexLogin($path) {
    try {
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return }
        $tokens = (Get-Content -LiteralPath $path -Raw -Encoding UTF8 -ErrorAction Stop | ConvertFrom-Json).tokens
        if (-not $tokens.access_token -or -not $tokens.account_id -or -not $tokens.id_token) { return }
        $payload = $tokens.id_token.Split('.')[1].Replace('-', '+').Replace('_', '/')
        $payload += '=' * ((4 - $payload.Length % 4) % 4)
        $claims = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($payload)) | ConvertFrom-Json
        $accountType = Get-CodexAccountType $claims.'https://api.openai.com/auth'.chatgpt_plan_type
        if ($accountType) { return @{ AccountType = $accountType; Tokens = $tokens } }
    } catch { }
}

function Get-CodexUsage($login) {
    try {
        $t = $login.Tokens
        $h = @{ Authorization = "Bearer $($t.access_token)"; 'ChatGPT-Account-Id' = $t.account_id }
        $r = Invoke-RestMethod -Uri 'https://chatgpt.com/backend-api/wham/usage' -Headers $h -UserAgent 'codex_cli_rs' -TimeoutSec 10 -MaximumRedirection 0 -ErrorAction Stop
        if ($r.plan_type -and (Get-CodexAccountType $r.plan_type) -ne $login.AccountType) {
            return @{ Fail = '작업 공간을 다시 선택해 주세요' }
        }
        $rl = $r.rate_limit
        $rows = foreach ($w in @($rl.primary_window, $rl.secondary_window)) {
            if (-not $w -or $null -eq $w.used_percent -or -not $w.limit_window_seconds) { continue }
            $reset = $null
            if ($w.reset_at) { $reset = [DateTimeOffset]::FromUnixTimeSeconds([long]$w.reset_at) }
            [pscustomobject]@{ Name = (Get-WindowName $w.limit_window_seconds); Pct = [double]$w.used_percent; Reset = $reset }
        }
        if (-not $rows) { return @{ Fail = '표시할 사용량 한도가 없어요' } }
        $note = ''
        if ($rl.limit_reached) { $note = '한도 도달' }
        return @{ Rows = @($rows); Note = $note }
    } catch {
        switch([int]$_.Exception.Response.StatusCode){
            401 {return @{Fail='인증 만료 (401) · 다시 로그인'}}
            403 {return @{Fail='접근 거절 (403)'}}
            429 {return @{Rest=$true}}
        }
        return $null
    }
}

# ── 안티그래비티 ──────────────────────────────────────────
# 앱의 모델 할당량 화면과 같은 요약에서 Gemini(Rows)와 Claude(Extra)의 5시간·주간 한도를 따로 읽는다.

function Read-Provider {
    if (!$id -or !$service) {throw 'missing'}
    $links=Join-Path $base 'links.json'
    $linked=$false
    if(Test-Path -LiteralPath $links){
        $link=(Get-Content $links -Raw -Encoding UTF8|ConvertFrom-Json).$id
        if($link){
            $patterns=@{Claude='^\.claude\z';GPT='^claude-usage-widget\\codex-(personal|business)\z';Anti='^claude-usage-widget\\private-[a-z0-9_-]{1,32}\z'}
            if($link.service -ne $service -or $link.relative -isnot [string] -or $link.relative -notmatch $patterns[$service]){throw 'link'}
            $homeDir=Join-Path $HOME $link.relative
            $linked=$true
            if(!(Test-Path -LiteralPath $homeDir)){return @{Fail='기존 로그인 폴더 확인 필요'}}
        }
    }
    if (!(Test-Path $homeDir)) {
        if (!$login) {return @{Fail='로그인 필요'}}
        [void][IO.Directory]::CreateDirectory($homeDir)
        $sid=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
        & icacls.exe $homeDir /inheritance:r /grant:r "*${sid}:(OI)(CI)F" '*S-1-5-18:(OI)(CI)F' | Out-Null
        if ($LASTEXITCODE) {throw 'acl'}
        if ($service -eq 'Anti') {& cipher.exe /E $homeDir | Out-Null}
    }
    $dir=Get-Item -LiteralPath $homeDir
    if ((!$linked -and !$dir.GetAccessControl().AreAccessRulesProtected) -or ($dir.Attributes -band [IO.FileAttributes]::ReparsePoint)) {throw 'acl'}
    switch ($service) {
        Claude {
            $env:CLAUDE_CONFIG_DIR=$homeDir
            $exe=(Get-Command claude.exe -ErrorAction SilentlyContinue).Source
            if (!$exe) {$exe=Get-ChildItem "$env:LOCALAPPDATA\Claude-Data\*\claude-code\*\*\claude.exe" -ErrorAction SilentlyContinue|Sort-Object LastWriteTime -Descending|Select-Object -First 1 -ExpandProperty FullName}
            if (!$exe -and (Test-Path -LiteralPath "$env:USERPROFILE\.local\bin\claude.exe" -PathType Leaf)) {$exe="$env:USERPROFILE\.local\bin\claude.exe"}
            if (!$exe) {return @{Fail='Claude Code 설치 필요'}}
            if ($login) {
                Write-Host '브라우저에서 Claude에 로그인해 주세요.'
                & $exe auth login | ForEach-Object {
                    # 브라우저가 안 열리는 컴퓨터가 있어, 화면에 나온 로그인 주소를 복사해 둔다
                    if ($_ -match '(https://claude\.(ai|com)/\S+)') {
                        $address=$Matches[1]
                        try {Set-Clipboard -Value $address} catch {Write-Host $address}
                        Write-Host ''
                        Write-Host '창이 안 열리면: 크롬 주소창을 누르고 Ctrl+V, Enter (로그인 주소를 복사해 두었습니다)'
                        Write-Host '브라우저에 코드가 나오면: 복사해서 이 창에 붙여 넣고 Enter'
                    } elseif ($_ -notmatch 'Opening browser|browser didn') {Write-Host $_}
                }
                return
            }
            $CredFile=Join-Path $homeDir '.credentials.json'
            return Get-ClaudeUsage
        }
        GPT {
            $env:CODEX_HOME=$homeDir
            $exe=(Get-Command codex.cmd,codex.exe -ErrorAction SilentlyContinue|Select-Object -First 1).Source
            if (!$exe) {return @{Fail='Codex CLI 설치 필요'}}
            if ($login) {& $exe login | Out-Host;return}
            $account=Get-CodexLogin (Join-Path $homeDir 'auth.json')
            if (!$account) {return @{Fail='개인 또는 비즈니스로 로그인 필요'}}
            if($linked){
                $active=Get-CodexLogin (Join-Path $HOME '.codex\auth.json')
                if($active -and $active.Tokens.account_id -eq $account.Tokens.account_id -and $active.AccountType -eq $account.AccountType){$account=$active}
            }
            $result=Get-CodexUsage $account
            if ($result) {$result.Plan=if ($account.AccountType -eq 'business') {'비즈니스'} else {'개인'}}
            return $result
        }
        Anti {
            $exe=Join-Path $HOME '.gemini\bin\agy.exe'
            if (!(Test-Path $exe)) {return @{Fail='Antigravity CLI 설치 필요'}}
            if (!($dir.Attributes -band [IO.FileAttributes]::Encrypted)) {return @{Fail='Windows EFS 암호화 필요'}}
            $env:HOME=$homeDir
            $env:USERPROFILE=$homeDir
            $env:GEMINI_HOME=Join-Path $homeDir '.gemini'
            $env:ANTIGRAVITY_APP_DATA_DIR=Join-Path $env:GEMINI_HOME 'antigravity-cli'
            $env:AGY_UNIFIED_LOGIN='false'
            $env:AGY_CLI_FORCE_FILE_TOKEN_STORAGE='true'
            Set-Location $homeDir
            if ($login) {& $exe login | Out-Host;return}
            $r=& (Join-Path $PSScriptRoot 'ag-query.ps1') -Executable $exe
            if ($r.Rows) {return @{Rows=$r.Rows;Extra=$r.Extra}}
            if ($r -eq 'changed') {return @{Fail='계정 전환 중 · 조회 실패'}}
            if ($r -eq 'empty') {return @{Fail='사용량 한도 응답 없음'}}
            if ($r -eq 'login') {return @{Fail='로그인 필요'}}
        }
    }
}
try {
    $r=Read-Provider
    if ($login) {
        if ($r.Fail) {Write-Host $r.Fail;[void](Read-Host 'Enter')}
        return
    }
    if ($r.Rest) {$r=@{Fail='조회 제한 · 5분 후 재시도'}}
    if (!$r) {$r=@{Fail='조회 실패'}}
    foreach ($row in $r.Rows) {if ($row.Reset) {$row.Reset=([DateTimeOffset]$row.Reset).ToString('o')}}
    $r|ConvertTo-Json -Compress -Depth 5
} catch {
    if ($login) {Write-Host '연결을 시작하지 못했습니다. 설치 상태와 폴더 권한을 확인하세요.';[void](Read-Host 'Enter')}
    else {'{"Fail":"조회 실패"}'}
}
