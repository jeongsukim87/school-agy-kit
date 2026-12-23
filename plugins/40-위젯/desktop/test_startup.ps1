$ErrorActionPreference='Stop'
$fixture=Join-Path $env:TEMP ([guid]::NewGuid().ToString())
$oldLocal=$env:LOCALAPPDATA
$record=[Collections.ArrayList]::new()
function Start-Process($FilePath,$ArgumentList,$WorkingDirectory,$WindowStyle){[void]$record.Add($ArgumentList)}
function Get-CimInstance($Filter){
    foreach($arg in $record){
        [pscustomobject]@{SessionId=[Diagnostics.Process]::GetCurrentProcess().SessionId;ProcessId=-1;CommandLine=$arg}
    }
}
function Start-Sleep($Seconds){}
try {
    $env:LOCALAPPDATA=$fixture
    $names=[ordered]@{lesson='시간표위젯.pyw';usage='widget.ps1';shortcut='바로가기위젯.pyw';calendar='달력위젯.pyw'}
    [void][IO.Directory]::CreateDirectory("$fixture\widget")
    [void][IO.Directory]::CreateDirectory("$fixture\school-usage-widget\usage")
    foreach($n in $names.Values){[IO.File]::WriteAllText("$fixture\widget\$n",'')}
    [IO.File]::WriteAllText("$fixture\school-usage-widget\usage\widget.ps1",'')
    [IO.File]::WriteAllText("$fixture\dock.pyw",'')
    [IO.File]::WriteAllText("$fixture\root.txt",$fixture)
    $launcher="$fixture\Start-Widgets.ps1"
    Copy-Item -LiteralPath "$PSScriptRoot\Start-Widgets.ps1" -Destination $launcher
    $state="$fixture\startup.json"
    foreach($mask in 0..15){
        $record.Clear()
        $choices=@()
        $bit=1
        foreach($k in $names.Keys){
            if($mask -band $bit){$choices+=$k}
            $bit*=2
        }
        [IO.File]::WriteAllText($state,(ConvertTo-Json -InputObject @{checked=$choices}))
        & $launcher -Only snapshot
        & $launcher -Only restore
        & $launcher -Only restore
        if($record.Count -ne (1+$choices.Count) -or !($record -match 'dock\.pyw')){throw "count $mask"}
        foreach($k in $names.Keys){
            if([bool]($record -match [regex]::Escape($names[$k])) -ne ($k -in $choices)){throw "$mask $k"}
        }
    }
    $record.Clear()
    [IO.File]::WriteAllText($state,'{')
    & $launcher -Only restore
    if($record.Count -ne 1 -or !($record -match 'dock\.pyw')){throw 'invalid settings'}
    # 두 달력이 함께 있으면 키트 달력 하나만 켠다.
    [IO.File]::WriteAllText("$fixture\widget\kit_calendar.pyw",'')
    $record.Clear()
    & $launcher -Only calendar
    if($record.Count -ne 1 -or !($record -match 'kit_calendar\.pyw')){throw 'two calendars'}
    'PASS 16 selections, repeated launch, invalid settings'
} finally {
    $env:LOCALAPPDATA=$oldLocal
    if((Split-Path $fixture) -eq $env:TEMP -and (Split-Path $fixture -Leaf) -match '^[a-f0-9-]{36}$'){
        Remove-Item -LiteralPath $fixture -Recurse -Force
    }
}
