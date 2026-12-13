param([ValidateSet('personal', 'business')][string]$LoginAccount)

$CodexHomes = @{
    personal = Join-Path $PSScriptRoot 'codex-personal'
    business = Join-Path $PSScriptRoot 'codex-business'
}
if ($LoginAccount) {
    $accountLabel = if ($LoginAccount -eq 'business') { '비즈니스' } else { '개인' }
    Write-Host "브라우저가 열리면 ChatGPT에 로그인한 뒤 '$accountLabel' 작업 공간을 선택하세요."
    try {
        $cli = Get-Command codex.cmd -ErrorAction Stop
        $env:CODEX_HOME = $CodexHomes[$LoginAccount]
        [void](New-Item -ItemType Directory -Path $env:CODEX_HOME -Force -ErrorAction Stop)
        & $cli.Source login
        if ($LASTEXITCODE -eq 0) { Write-Host '위젯을 오른쪽 클릭하고 [지금 새로고침]을 누르세요.' }
    } catch {
        Write-Host 'Codex 로그인 명령을 시작하지 못했습니다.'
    }
    [void](Read-Host 'Enter를 누르면 이 창이 닫힙니다')
    return
}

$mutex = New-Object Threading.Mutex($false, 'Local\SchoolUsageWidgetLite')
if (-not $mutex.WaitOne(0)) { exit }







Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type -Namespace Win -Name Api -MemberDefinition @'
[DllImport("user32.dll")] public static extern bool ReleaseCapture();
[DllImport("user32.dll")] public static extern int SendMessage(System.IntPtr h, int msg, int wp, int lp);
[DllImport("user32.dll")] public static extern bool ShowWindow(System.IntPtr h, int cmd);
'@
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$KST = [TimeSpan]::FromHours(9)
$PosFile = Join-Path $env:APPDATA 'school-usage-widget.json'
$CacheFile = Join-Path $env:APPDATA 'school-usage-widget-cache.json'
$CredFile = Join-Path $env:USERPROFILE '.claude\.credentials.json'
$CodexAuth = Join-Path $env:USERPROFILE '.codex\auth.json'
$AgDaemons = @('antigravity', 'antigravity-cli') | ForEach-Object { Join-Path $env:USERPROFILE ".gemini\$_\daemon" }
$HistFile = Join-Path $env:APPDATA 'Claude\plan-usage-history.json'
$HistFile = @($HistFile) + @(Get-ChildItem (Join-Path $env:LOCALAPPDATA 'Packages\Claude_*\LocalCache\Roaming\Claude\plan-usage-history.json') -ErrorAction SilentlyContinue | ForEach-Object FullName) |
    Where-Object { Test-Path $_ } | Sort-Object { (Get-Item $_).LastWriteTime } -Descending | Select-Object -First 1

function New-Section($key, $title, $color, $empty, $label = '') {
    @{ Key = $key; Title = $title; Color = $color; Empty = $empty; Label = $label; Match = ''; Rows = @(); Note = ''; At = ''; Ok = $false; Show = $true; Stale = $false; Off = $false; Away = $false; Icon = $null }
}
$Sections = @(
    (New-Section 'claude' '클로드' ([Drawing.Color]::FromArgb(232, 146, 110)) '사용량 읽는 중… (인터넷 기다리는 중)'),
    (New-Section 'personal' 'GPT 개인' ([Drawing.Color]::FromArgb(110, 180, 255)) '오른쪽 클릭 → GPT 개인 연결' '개인'),
    (New-Section 'business' 'GPT 비즈니스' ([Drawing.Color]::FromArgb(110, 180, 255)) '오른쪽 클릭 → GPT 비즈니스 연결' '비즈')
)



$AgAccounts = @()
try { $AgAccounts = @((Get-Content (Join-Path $PSScriptRoot 'usage-widget-accounts.json') -Raw -Encoding UTF8 -ErrorAction Stop | ConvertFrom-Json).antigravity | Where-Object { $_.label -and $_.match }) } catch { }
if ($AgAccounts.Count) {
    foreach ($acc in $AgAccounts) {
        $sec = New-Section "ag_$($acc.label)" "안티그래비티 $($acc.label)" ([Drawing.Color]::FromArgb(176, 150, 255)) '아직 기록 없음 · 이 계정으로 한 번 켜면 기억해요' ([string]$acc.label)
        $sec.Match = [string]$acc.match
        $Sections += $sec
    }
} else {
    $Sections += New-Section 'ag' '안티그래비티' ([Drawing.Color]::FromArgb(176, 150, 255)) '안티그래비티를 켜면 보여요'
}
function Test-Ag($s) { return $s.Key -like 'ag*' }


$State = @{ At = ''; FastTries = 0; ClaudeWait = [DateTimeOffset]::MinValue; AgCli = ''; Pick = $null }

$HasPick = $false


function Get-Token {
    $j = Get-Content $CredFile -Raw -Encoding UTF8 -ErrorAction Stop | ConvertFrom-Json
    if (-not $j.claudeAiOauth.accessToken) { throw '로그인이 필요합니다' }
    return $j.claudeAiOauth.accessToken
}

function Get-ClaudeUsage {
    try {
        $token = Get-Token
        $call = { param($t) Invoke-RestMethod -Uri 'https://api.anthropic.com/api/oauth/usage' -TimeoutSec 10 -UserAgent 'claude-code' `
            -Headers @{ Authorization = "Bearer $t"; 'anthropic-beta' = 'oauth-2025-04-20' } }
        try { $r = & $call $token }
        catch {
            $code = 0; if ($_.Exception.Response) { $code = [int]$_.Exception.Response.StatusCode }
            if ($code -eq 429) { $State.ClaudeWait = [DateTimeOffset]::UtcNow.AddMinutes(5); return @{ Rest = $true } }
            else { throw }
        }
        if ($null -eq $r.five_hour.utilization -and $null -eq $r.seven_day.utilization) { return $null }
        $rows = foreach ($k in @(@('five_hour', '5시간'), @('seven_day', '7일'))) {
            $o = $r.($k[0]); if ($null -eq $o.utilization) { continue }; $reset = $null
            if ($o.resets_at) { $reset = [DateTimeOffset]::Parse([string]$o.resets_at) }
            [pscustomobject]@{ Name = $k[1]; Pct = [double]$o.utilization; Reset = $reset }
        }
        return @{ Rows = @($rows); Note = '' }
    } catch { }
    try {
        $s = (Get-Content $HistFile -Raw -Encoding UTF8 -ErrorAction Stop | ConvertFrom-Json).samples | Select-Object -Last 1
        if ($null -eq $s.u.fh -and $null -eq $s.u.sd) { return $null }
        $rows = @(
            [pscustomobject]@{ Name = '5시간'; Pct = [double]$s.u.fh; Reset = $null },
            [pscustomobject]@{ Name = '7일'; Pct = [double]$s.u.sd; Reset = $null })
        $at = [DateTimeOffset]::FromUnixTimeMilliseconds([long]$s.t).ToOffset($KST).ToString('HH:mm')
        return @{ Rows = $rows; Note = "앱 기록 $at"; Partial = $true }
    } catch { }
    return $null
}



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
        if ($_.Exception.Response -and [int]$_.Exception.Response.StatusCode -in 401, 403) {
            return @{ Fail = '오른쪽 메뉴에서 다시 연결해 주세요' }
        }
        return $null
    }
}


function New-AgQuotaRow($name, $quota) {

    $remaining = [Math]::Max(0.0, [Math]::Min(1.0, [double]$quota.remainingFraction))
    $reset = $null
    if ($quota.resetTime) {
        try { $reset = [DateTimeOffset]$quota.resetTime } catch { }
    }
    [pscustomobject]@{ Name = $name; Pct = [Math]::Round((1 - $remaining) * 100, 1); Reset = $reset }
}


function Get-AgUsages {

    $hubs = @(foreach ($dir in $AgDaemons) {
        $isCli = $dir -like '*antigravity-cli*'
        Get-ChildItem $dir -Filter 'hub_*.json' -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending |
            ForEach-Object { try { Get-Content $_.FullName -Raw -ErrorAction Stop | ConvertFrom-Json | Add-Member -NotePropertyName Cli -NotePropertyValue $isCli -PassThru } catch { } } |
            Where-Object { $_.pid -and $_.httpPort -and (Get-Process -Id ([int]$_.pid) -ErrorAction SilentlyContinue) }
    })
    $out = @(); $seen = @{}
    foreach ($hub in $hubs) {
        $u = Get-AgUsage $hub
        if (-not $u -or -not $u.Rows) { continue }
        $u.Cli = [bool]$hub.Cli
        $k = [string]$u.Email
        if ($k -and $seen[$k]) { if ($u.Cli) { $seen[$k].Cli = $true }; continue }
        $seen[$k] = $u; $out += $u
    }
    return @{ Any = [bool]$hubs.Count; List = $out }
}

function Get-AgUsage($hub) {

    $base = "http://127.0.0.1:$($hub.httpPort)/exa.language_server_pb.LanguageServerService"
    $request = @{
        Method = 'Post'
        ContentType = 'application/json'
        Headers = @{ 'X-Codeium-Csrf-Token' = [string]$hub.csrfToken; 'Connect-Protocol-Version' = '1' }
        TimeoutSec = 6
        MaximumRedirection = 0
        ErrorAction = 'Stop'
    }
    $body = '{"metadata":{"ideName":"antigravity","extensionName":"antigravity","locale":"ko"}}'
    $status = $null; $email = ''
    try {
        $status = Invoke-RestMethod @request -Uri "$base/GetUserStatus" -Body $body
        $email = [string]$status.userStatus.email
    } catch { }
    try {
        $summary = Invoke-RestMethod @request -Uri "$base/RetrieveUserQuotaSummary" -Body '{}'
        $buckets = $summary.response.groups | ForEach-Object { $_.buckets }
        $rows = @(foreach ($window in ([ordered]@{ 'gemini-5h' = '5시간'; 'gemini-weekly' = '7일' }).GetEnumerator()) {
            $bucket = $buckets | Where-Object bucketId -EQ $window.Key | Select-Object -First 1
            if ($bucket) { New-AgQuotaRow $window.Value $bucket }
        })
        if ($rows.Count) { return @{ Rows = $rows; Note = ''; Email = $email } }
    } catch { }

    try {
        $quota = $status.userStatus.cascadeModelConfigData.clientModelConfigs |
            Where-Object { $_.quotaInfo -and $_.label -like 'Gemini*' } |
            ForEach-Object { $_.quotaInfo } | Sort-Object { [double]$_.remainingFraction } | Select-Object -First 1
        if ($quota) {
            return @{ Rows = @(New-AgQuotaRow '한도' $quota); Note = '이 버전에서 주간·5시간 구분을 읽지 못했어요'; Email = $email }
        }
    } catch { }
    return $null
}

function Save-Cache {
    try {
        $o = @{ AgQuotaVersion = 1; Pick = [string]$Prefs.Pick; AgCli = [string]$State.AgCli }
        foreach ($s in $Sections) {
            $o[$s.Key] = @{ At = $s.At; Stale = [bool]($s.Stale -and -not $s.Off -and -not $s.Away); Note = [string]$s.Note; Rows = @($s.Rows | ForEach-Object {
                @{ Name = $_.Name; Pct = $_.Pct; Reset = $(if ($_.Reset) { $_.Reset.ToString('o') } else { '' }) } }) }
        }
        [IO.File]::WriteAllText($CacheFile, ($o | ConvertTo-Json -Depth 6), (New-Object Text.UTF8Encoding $false))
    } catch { }
}
function Read-Cache {
    try {
        $c = Get-Content $CacheFile -Raw -Encoding UTF8 -ErrorAction Stop | ConvertFrom-Json
        if ($c.AgCli) { $State.AgCli = [string]$c.AgCli }
        foreach ($s in $Sections) {
            $v = $c.($s.Key)
            if (-not $v -or -not $v.Rows) { continue }
            $isAg = Test-Ag $s
            $s.Rows = @($v.Rows | Where-Object { -not $isAg -or $_.Name -in @('Gemini', '5시간', '7일', '한도') } | ForEach-Object {
                $rs = $null; if ($_.Reset) { $rs = [DateTimeOffset]::Parse([string]$_.Reset) }
                $name = $_.Name
                if ($isAg -and ($c.AgQuotaVersion -ne 1 -or $name -eq 'Gemini')) { $name = '한도' }
                [pscustomobject]@{ Name = $name; Pct = [double]$_.Pct; Reset = $rs } })
            $s.At = [string]$v.At
            $s.Note = "$($s.At) 값 · 읽는 중"; $s.Stale = $true
        }
    } catch { }
}

function Get-ResetText($reset) {
    if (-not $reset) { return '' }
    if ($reset -lt [DateTimeOffset]::UtcNow) { return '초기화됨' }
    if (($reset - [DateTimeOffset]::UtcNow).TotalHours -lt 24) { return $reset.ToOffset($KST).ToString('HH:mm') }
    return $reset.ToOffset($KST).ToString('MM\/dd')
}

function Get-BarColor($pct) {
    if ($pct -ge 90) { return [Drawing.Color]::FromArgb(239, 68, 68) }
    if ($pct -ge 70) { return [Drawing.Color]::FromArgb(250, 204, 21) }
    return [Drawing.Color]::FromArgb(74, 222, 128)
}




$W = 236; $RowH = 18; $Pad = 5
$form = New-Object Windows.Forms.Form
$form.FormBorderStyle = 'None'
$form.TopMost = $true
$form.ShowInTaskbar = $false
$form.StartPosition = 'Manual'
$form.BackColor = [Drawing.Color]::FromArgb(24, 24, 27)
$form.Opacity = 0.92
$form.Size = New-Object Drawing.Size $W, 78

$Prefs = @{ X = $null; Y = $null; Hide = @(); Scale = 1.0; Pick = '' }
try {
    $p = Get-Content $PosFile -Raw -ErrorAction Stop | ConvertFrom-Json
    $Prefs.X = $p.X; $Prefs.Y = $p.Y
    if ($p.Hide) { $Prefs.Hide = @($p.Hide) }
    if ($p.Pick) { $Prefs.Pick = [string]$p.Pick }
    if ($p.Scale) { $Prefs.Scale = [Math]::Min(2.0, [Math]::Max(0.7, [double]$p.Scale)) }
} catch { }
foreach ($s in $Sections) { $s.Show = -not ($Prefs.Hide -contains $s.Key) }
if ($Prefs.Hide -contains 'codex') {
    foreach ($s in $Sections) { if ($CodexHomes.ContainsKey($s.Key)) { $s.Show = $false } }
}
if ($Prefs.Hide -contains 'ag') { foreach ($s in $Sections) { if (Test-Ag $s) { $s.Show = $false } } }

function Save-Prefs {
    try {
        $Prefs.X = $form.Left; $Prefs.Y = $form.Top
        $Prefs.Hide = @($Sections | Where-Object { -not $_.Show } | ForEach-Object { $_.Key })
        @{ X = $Prefs.X; Y = $Prefs.Y; Hide = $Prefs.Hide; Scale = $Prefs.Scale; Pick = $Prefs.Pick } | ConvertTo-Json | Set-Content $PosFile -Encoding UTF8
    } catch { }
}

$IconDir = Join-Path $env:APPDATA 'school-usage-widget-icons'
function Get-AppIcon($key) {
    $file = Join-Path $IconDir "$key.png"
    if (-not (Test-Path $file)) {
        try {
            [void](New-Item -ItemType Directory -Force $IconDir)
            $img = $null
            if ($key -eq 'claude' -or $key -eq 'codex') {
                $pkg = Get-AppxPackage -Name $(if ($key -eq 'claude') { 'Claude' } else { 'OpenAI.Codex' }) | Select-Object -First 1
                foreach ($n in 'Square44x44Logo.targetsize-64_altform-unplated.png', 'Square44x44Logo.targetsize-48_altform-unplated.png', 'Square44x44Logo.png') {
                    $f = Join-Path $pkg.InstallLocation "assets\$n"
                    if (Test-Path $f) { $img = New-Object Drawing.Bitmap ([Drawing.Image]::FromFile($f)); break }
                }
            } else {
                $img = [Drawing.Icon]::ExtractAssociatedIcon((Join-Path $env:LOCALAPPDATA 'Programs\Antigravity\Antigravity.exe')).ToBitmap()
            }
            if ($img) { $img.Save($file, [Drawing.Imaging.ImageFormat]::Png) }
        } catch { }
    }
    try { $ms = New-Object IO.MemoryStream (, [IO.File]::ReadAllBytes($file)); return [Drawing.Image]::FromStream($ms) } catch { return $null }
}
foreach ($s in $Sections) {
    $s.Icon = Get-AppIcon $(if ($CodexHomes.ContainsKey($s.Key)) { 'codex' } elseif (Test-Ag $s) { 'ag' } else { $s.Key })
}

function Test-Visible($s) { return ($s.Show -and [bool]$s.Rows) }
function Get-SectionLines($s) { return [Math]::Max(1, @($s.Rows).Count) }


$NoteH = 14
$PickH = 16
function Get-PickText {
    $p = $State.Pick
    if (-not $p) { return '맡길 AI ▶ 계산 중…' }
    $who = if ($p.pick) { $p.pick.name } elseif ($p.override -eq 'none') { '맡기지 않음' } else { '없음 (모두 빠듯)' }
    $mark = if ($p.override -and $p.override -ne 'none' -and $p.pickedBy -eq '선생님이 고름') { ' (고정)' } else { '' }
    return "맡길 AI ▶ $who$mark · 클로드 $($p.claude.mode)"
}
function Get-FailNote($s) {
    if (-not $s.Stale -or -not @($s.Rows).Count) { return '' }
    return "⚠ $($s.Note)"
}
function Get-SectionBodyHeight($s) {
    $h = (Get-SectionLines $s) * $RowH
    if ($s.Label) { return [Math]::Max(28, $h) }
    return $h
}
function Get-SectionHeight($s) {
    $h = Get-SectionBodyHeight $s
    if (Get-FailNote $s) { $h += $NoteH }
    return $h
}

function Update-Shape {
    $h = $Pad
    $n = 0
    foreach ($s in $Sections) { if (Test-Visible $s) { if ($n) { $h += 5 }; $h += Get-SectionHeight $s; $n++ } }
    if (-not $n) { $h += 40 } elseif ($HasPick) { $h += 5 + $PickH }
    $h += $Pad
    $sw = [int][Math]::Round($W * $Prefs.Scale); $sh = [int][Math]::Round($h * $Prefs.Scale)
    if ($form.Width -eq $sw -and $form.Height -eq $sh -and $form.Region) { return }
    $form.Size = New-Object Drawing.Size $sw, $sh

    $scr = [Windows.Forms.Screen]::FromPoint($form.Location).WorkingArea
    if ($form.Bottom -gt $scr.Bottom) { $form.Top = [Math]::Max($scr.Top, $scr.Bottom - $sh - 4) }
    if ($form.Right -gt $scr.Right) { $form.Left = [Math]::Max($scr.Left, $scr.Right - $sw - 4) }
    $r = [int](12 * $Prefs.Scale)
    $path = New-Object Drawing.Drawing2D.GraphicsPath
    $path.AddArc(0, 0, $r, $r, 180, 90); $path.AddArc($sw - $r, 0, $r, $r, 270, 90)
    $path.AddArc($sw - $r, $sh - $r, $r, $r, 0, 90); $path.AddArc(0, $sh - $r, $r, $r, 90, 90); $path.CloseFigure()
    $form.Region = New-Object Drawing.Region $path
    $form.Invalidate()
}

function Set-Scale($v) {
    $Prefs.Scale = [Math]::Round([Math]::Min(2.0, [Math]::Max(0.7, $v)), 1)
    Update-Shape
    Save-Prefs
}

$area = [Windows.Forms.Screen]::PrimaryScreen.WorkingArea
$form.Location = New-Object Drawing.Point ($area.Right - ($W + 16)), ($area.Bottom - 130)
if ($null -ne $Prefs.X) {
    $pt = New-Object Drawing.Point ([int]$Prefs.X), ([int]$Prefs.Y)
    if ([Windows.Forms.Screen]::AllScreens | Where-Object { $_.WorkingArea.Contains($pt) }) { $form.Location = $pt }
}

$font = New-Object Drawing.Font('맑은 고딕', 8.5)
$fontSmall = New-Object Drawing.Font('맑은 고딕', 7.5)
$gray = New-Object Drawing.SolidBrush ([Drawing.Color]::FromArgb(161, 161, 170))
$dim = New-Object Drawing.SolidBrush ([Drawing.Color]::FromArgb(105, 105, 115))
$white = New-Object Drawing.SolidBrush ([Drawing.Color]::White)
$warn = New-Object Drawing.SolidBrush ([Drawing.Color]::FromArgb(250, 190, 90))
$track = New-Object Drawing.SolidBrush ([Drawing.Color]::FromArgb(63, 63, 70))
$line = New-Object Drawing.Pen ([Drawing.Color]::FromArgb(50, 50, 56))
$right = New-Object Drawing.StringFormat; $right.Alignment = 'Far'
$center = New-Object Drawing.StringFormat; $center.Alignment = 'Center'

$form.Add_Paint({ param($sender, $ev)
    $g = $ev.Graphics
    $g.ScaleTransform([float]$Prefs.Scale, [float]$Prefs.Scale)
    $g.SmoothingMode = 'AntiAlias'
    $g.InterpolationMode = 'HighQualityBicubic'
    $g.TextRenderingHint = 'ClearTypeGridFit'
    $y = $Pad
    $first = $true
    foreach ($s in $Sections) {
        if (-not (Test-Visible $s)) { continue }
        if (-not $first) { $g.DrawLine($line, 8, $y + 2, $W - 8, $y + 2); $y += 5 }
        $first = $false
        $bodyHeight = Get-SectionBodyHeight $s
        $isCodex = $CodexHomes.ContainsKey($s.Key)
        $logoHeight = if ($s.Label) { 28 } else { 16 }
        $iy = $y + ($bodyHeight - $logoHeight) / 2
        if ($s.Icon) { $g.DrawImage($s.Icon, 8, [float]$iy, 16, 16) } else { $g.DrawString($s.Title.Substring(0, 1), $font, $white, 9, [float]$iy) }
        if ($s.Label) {
            $g.DrawString($s.Label, $fontSmall, $white, (New-Object Drawing.RectangleF 3, ($iy + 16), 26, 12), $center)
        }
        if (-not @($s.Rows).Count) {
            $message = if ($isCodex -and $s.Note) { $s.Note } else { $s.Empty }
            $g.DrawString($message, $fontSmall, $gray, 30, $y + 2)
        } else {
            $fg = $white; $sub = $gray
            if ($s.Stale) { $fg = $dim; $sub = $dim }
            $yy = $y
            foreach ($item in $s.Rows) {
                $nm = $item.Name
                $g.DrawString($nm, $font, $fg, 30, $yy)
                $g.FillRectangle($track, 72, $yy + 5, 78, 8)
                $w = [int](78 * [Math]::Min(100, [Math]::Max(0, $item.Pct)) / 100)
                if ($w -gt 0) {
                    $bc = Get-BarColor $item.Pct
                    if ($s.Stale) { $bc = [Drawing.Color]::FromArgb(120, $bc) }
                    $g.FillRectangle((New-Object Drawing.SolidBrush $bc), 72, $yy + 5, $w, 8)
                }
                $g.DrawString(('{0:N0}%' -f $item.Pct), $font, $fg, (New-Object Drawing.RectangleF 150, $yy, 39, $RowH), $right)
                $rt = Get-ResetText $item.Reset
                if ((Test-Ag $s) -and $s.Off) { $rt = '꺼짐' }
                $g.DrawString($rt, $fontSmall, $sub, 192, $yy + 1)
                $yy += $RowH
            }
        }
        $y += $bodyHeight
        $fn = Get-FailNote $s
        if ($fn) { $g.DrawString($fn, $fontSmall, $warn, 30, $y); $y += $NoteH }
    }
    if ($first) {
        $g.DrawString('표시할 사용량이 없습니다', $font, $white, 9, $y + 1)
        $g.DrawString('앱 로그인 후 우클릭 → 지금 새로고침', $fontSmall, $gray, 9, $y + 21)
    } elseif ($HasPick) {
        $g.DrawLine($line, 8, $y + 2, $W - 8, $y + 2); $y += 5
        $g.DrawString((Get-PickText), $fontSmall, $white, 8, $y + 1)
    }
})

$tip = New-Object Windows.Forms.ToolTip
$tip.InitialDelay = 300
function Update-Tip {
    $t = foreach ($s in $Sections) {
        if (-not (Test-Visible $s)) { continue }
        $msg = $(if ($s.Note) { $s.Note } elseif ($s.At) { "$($s.At) 읽음" } else { '아직 못 읽음' })
        "$($s.Title): $msg"
    }
    $pk = @()
    if ($State.Pick) {
        $pk = @('', "클로드 $($State.Pick.claude.mode): $($State.Pick.claude.why)", "맡길 AI 고른 방법: $($State.Pick.pickedBy)")
        $pk += @($State.Pick.ranking | ForEach-Object { "  $($_.name): 오늘 몫 $($_.score) · $($_.state)$(if ($_.note) { ' · ' + $_.note })" })
    }
    $tip.SetToolTip($form, (@($t) + $pk + '', '크기: Ctrl+마우스 휠 · 메뉴: 오른쪽 클릭') -join "`n")
}

$form.Add_MouseWheel({ param($sender, $ev)
    if ([Windows.Forms.Control]::ModifierKeys -ne 'Control') { return }
    Set-Scale ($Prefs.Scale + $(if ($ev.Delta -gt 0) { 0.1 } else { -0.1 }))
})

$form.Add_MouseDown({ param($sender, $ev)
    if ($ev.Button -ne 'Left') { return }
    [void][Win.Api]::ReleaseCapture()
    [void][Win.Api]::SendMessage($form.Handle, 0xA1, 2, 0)
    Save-Prefs
})

function Set-Section($s, $u) {
    $now = [DateTimeOffset]::UtcNow.ToOffset($KST).ToString('HH:mm')
    $s.Off = $false; $s.Away = $false

    if ($u -and $u.Rest) {
        $s.Stale = $false
        if ($s.At) { $s.Note = "$($s.At) 값 · 잠시 쉬는 중" } else { $s.Note = '잠시 쉬는 중' }
        return
    }
    if ($u -and $u.Rows) {
        $s.Rows = $u.Rows; $s.Note = $u.Note; $s.Ok = -not $u.Partial; $s.Stale = [bool]$u.Partial
        if (-not $u.Partial) { $s.At = $now }
        return
    }
    $s.Ok = $false; $s.Stale = $true
    $why = '갱신 실패'
    if ($u -and $u.Fail) { $why = $u.Fail }
    if ($why -eq '꺼짐') { $s.Off = $true; $why = '꺼져 있음' }
    if (@($s.Rows).Count -and $s.At) { $s.Note = (@("$($s.At) 값", $why) | Where-Object { $_ }) -join ' · ' }
    elseif (@($s.Rows).Count) { $s.Note = $(if ($why) { $why } else { '갱신 실패' }) } else { $s.Note = $why }
}


function Update-Widget {
    $c = $Sections[0]
    if ($c.Show) {
        if ([DateTimeOffset]::UtcNow -ge $State.ClaudeWait) { Set-Section $c (Get-ClaudeUsage) }
        elseif ($c.At) { $c.Note = "$($c.At) 값 · 잠시 쉬는 중"; $c.Stale = $false }
    }
    $codexRetry = $false
    $activeLogin = Get-CodexLogin $CodexAuth
    foreach ($s in $Sections[1..2]) {
        if (-not $s.Show) { continue }
        $savedLogin = Get-CodexLogin (Join-Path $CodexHomes[$s.Key] 'auth.json')
        $usage = $null
        foreach ($login in @($activeLogin, $savedLogin)) {
            if (-not $login -or $login.AccountType -ne $s.Key) { continue }
            $usage = Get-CodexUsage $login
            if ($usage.Rows) { break }
        }
        if (-not $usage -and $activeLogin.AccountType -ne $s.Key -and $savedLogin.AccountType -ne $s.Key) {
            $usage = @{ Fail = $s.Empty }
        }
        if (-not $usage) { $codexRetry = $true }
        Set-Section $s $usage
    }
    $agShown = @($Sections | Where-Object { (Test-Ag $_) -and $_.Show })
    if ($agShown.Count) {
        $ag = Get-AgUsages
        foreach ($a in $agShown) {


            $mine = @($ag.List | Where-Object { -not $a.Match -or $_.Email -like "*$($a.Match)*" }) | Select-Object -First 1
            if ($mine) { if ($mine.Cli) { $State.AgCli = $a.Key }; Set-Section $a $mine; continue }
            if (-not $ag.Any) { Set-Section $a @{ Fail = '꺼짐' }; continue }
            if ($ag.List.Count) { Set-Section $a @{ Fail = '다른 계정 로그인 중' }; $a.Away = $true; continue }
            Set-Section $a $null
        }
    }
    $State.At = [DateTimeOffset]::UtcNow.ToOffset($KST).ToString('HH:mm')
    $visible = @($Sections | Where-Object { Test-Visible $_ })
    $State.Pick = $null
    if ($HasPick -and $visible.Count) { try { $State.Pick = Get-AiPick $visible $Prefs.Pick $State.AgCli } catch { } }
    $bad = ($c.Show -and ($c.Rows -or (Test-Path $CredFile)) -and -not $c.Ok -and [DateTimeOffset]::UtcNow -ge $State.ClaudeWait -and -not $c.Note.EndsWith('잠시 쉬는 중')) -or $codexRetry
    if ($bad -and $State.FastTries -lt 8) { $State.FastTries++; $timer.Interval = 15000 } else { $timer.Interval = 120000 }
    if (-not $bad) { $State.FastTries = 0 }
    Save-Cache

    if ($null -ne $Prefs.X) {
        $pt = New-Object Drawing.Point ([int]$Prefs.X), ([int]$Prefs.Y)
        if ($form.Location -ne $pt -and ([Windows.Forms.Screen]::AllScreens | Where-Object { $_.WorkingArea.Contains($pt) })) { $form.Location = $pt }
    }
    Update-Shape
    Update-Tip
    $form.Invalidate()
}

$menu = New-Object Windows.Forms.ContextMenuStrip
[void]$menu.Items.Add('지금 새로고침', $null, { Update-Widget })
[void]$menu.Items.Add('크게', $null, { Set-Scale ($Prefs.Scale + 0.1) })
[void]$menu.Items.Add('작게', $null, { Set-Scale ($Prefs.Scale - 0.1) })
[void]$menu.Items.Add('원래 크기', $null, { Set-Scale 1.0 })
[void]$menu.Items.Add((New-Object Windows.Forms.ToolStripSeparator))
foreach ($s in $Sections) {
    $mi = New-Object Windows.Forms.ToolStripMenuItem ("$($s.Title) 연결 시 보이기")
    $mi.Checked = $s.Show
    $mi.Tag = $s
    $mi.Add_Click({ param($sender, $e)
        $sec = $sender.Tag
        if ((Test-Visible $sec) -and @($Sections | Where-Object { Test-Visible $_ }).Count -le 1) { return }   # 마지막 표시 칸 보호
        $sec.Show = -not $sec.Show
        $sender.Checked = $sec.Show
        Save-Prefs
        Update-Widget
    })
    [void]$menu.Items.Add($mi)
}
[void]$menu.Items.Add((New-Object Windows.Forms.ToolStripSeparator))
foreach ($s in $Sections[1..2]) {
    $mi = New-Object Windows.Forms.ToolStripMenuItem ("$($s.Title) 연결")
    $mi.Tag = $s.Key
    $mi.Add_Click({ param($sender, $e)
        Start-Process -FilePath (Join-Path $PSHOME 'powershell.exe') -ArgumentList @(
            '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ('"{0}"' -f $PSCommandPath),
            '-LoginAccount', $sender.Tag
        )
    })
    [void]$menu.Items.Add($mi)
}
[void]$menu.Items.Add((New-Object Windows.Forms.ToolStripSeparator))
if ($HasPick) {
    $pm = New-Object Windows.Forms.ToolStripMenuItem '맡길 AI 고르기'
    $choices = @(@('', '자동 (남은 양 보고)')) + @($Sections | Where-Object { $_.Key -ne 'claude' } | ForEach-Object { , @($_.Key, $_.Title) }) + @(, @('none', '맡기지 않음 (클로드만)'))
    foreach ($ch in $choices) {
        $it = New-Object Windows.Forms.ToolStripMenuItem $ch[1]
        $it.Tag = $ch[0]
        $it.Add_Click({ param($sender, $e)
            $Prefs.Pick = [string]$sender.Tag
            foreach ($x in $sender.OwnerItem.DropDownItems) { $x.Checked = ($x.Tag -eq $Prefs.Pick) }
            Save-Prefs
            Update-Widget
        })
        $it.Checked = ($ch[0] -eq $Prefs.Pick)
        [void]$pm.DropDownItems.Add($it)
    }
    [void]$menu.Items.Add($pm)
    [void]$menu.Items.Add((New-Object Windows.Forms.ToolStripSeparator))
}
[void]$menu.Items.Add('끄기', $null, { $form.Close() })
$form.ContextMenuStrip = $menu

$timer = New-Object Windows.Forms.Timer
$timer.Interval = 120000
$timer.Add_Tick({ Update-Widget })
Read-Cache
Update-Shape
$form.Add_Shown({ $timer.Start(); Update-Widget })

[void][Win.Api]::ShowWindow($form.Handle, 0)
[Windows.Forms.Application]::Run($form)
$mutex.ReleaseMutex()
