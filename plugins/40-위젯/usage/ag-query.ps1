param([string]$Executable)
$ErrorActionPreference='Stop'
$exe=if ($Executable) {$Executable} else {Join-Path $HOME '.gemini\bin\agy.exe'}
function Read-Account {
    $line = & $exe login --status 2>&1 | Out-String
    if ($LASTEXITCODE -eq 0 -and $line -match '[^\s()]+@[^\s()]+') { return $Matches[0] }
}
try {
    $account=Read-Account
    if (!$account) {return 'login'}
    $info = & $exe usage --json 2>$null | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0 -or $info.status -eq 'error') {return 'failed'}
    if ((Read-Account) -ne $account) {return 'changed'}
    # Gemini 와 Claude(Opus·Sonnet) 는 한도를 따로 센다. 3p 묶음은 Extra 로 나눠 둔다
    $rows=@();$extra=@()
    foreach ($b in $info.command.data.groups.buckets) {
        if ($b.id -notin 'gemini-5h','gemini-weekly','3p-5h','3p-weekly' -or $null -eq $b.remaining_fraction) {continue}
        $reset=$null
        if ($b.reset_time) {$reset=([DateTimeOffset]$b.reset_time).ToString("o")}
        $line=[pscustomobject]@{Name=$(if($b.id -like '*-5h'){'5시간'}else{'7일'});Pct=[math]::Round(100*(1-[double]$b.remaining_fraction),1);Reset=$reset}
        if ($b.id -like '3p-*') {$extra+=$line} else {$rows+=$line}
    }
    if (!$rows.Count) {return 'empty'}
    [pscustomobject]@{Email=$account; Rows=@($rows|Sort-Object Name); Extra=@($extra|Sort-Object Name)}
} catch {return 'failed'}
