# 설정과 표시용 데이터만 저장한다. 인증 파일은 공급자별 폴더에 둔다.
function Write-State($path,$value){
    $temp="$path.tmp"
    $value|ConvertTo-Json -Depth 7|Set-Content -LiteralPath $temp -Encoding UTF8
    if(Test-Path -LiteralPath $path){[IO.File]::Replace($temp,$path,[NullString]::Value)}
    else{[IO.File]::Move($temp,$path)}
}
$cachePath=Join-Path $dir 'usage-cache.json'
$pickPath=Join-Path $dir 'pick.json'
$linksPath=Join-Path $dir 'links.json'
$S.retries=@{}
$S.pick='off'
if(Test-Path $linksPath){$S.links=Get-Content $linksPath -Raw -Encoding UTF8|ConvertFrom-Json}
function Read-State {
    try{
        $choice=(Get-Content $pickPath -Raw -Encoding UTF8|ConvertFrom-Json).choice
        if($choice -in 'off','auto' -or $choice -in $A.id){$S.pick=$choice}
    }catch{}
    try{$saved=Get-Content $cachePath -Raw -Encoding UTF8|ConvertFrom-Json}catch{return}
    foreach($rec in $A){
        $key=$rec.id
        $item=$saved.$key
        if(!$item.Rows){continue}
        try{
            foreach($line in @($item.Rows)+@($item.Extra|Where-Object {$_})){
                if($line.Reset){[void]([datetimeoffset]$line.Reset)}
                if($null -eq $line.Pct -or ([double]$line.Pct -lt 0 -or [double]$line.Pct -gt 100)){throw 'pct'}
            }
            $S.data[$key]=@{Rows=$item.Rows;Extra=$item.Extra;Checked=$item.Checked;Plan=$item.Plan;Fail='저장된 기록'}
        }catch{}
    }
}
function Get-Recommendation {
    $best=$null;$high=-1
    foreach($rec in $A){
        if($rec.hidden -or $rec.service -eq 'Claude' -or $S.pick -notin 'auto',$rec.id){continue}
        $item=$S.data[$rec.id]
        if(!$item.Rows -or $item.Fail -or $item.Note -eq '한도 도달'){continue}
        $score=100
        foreach($line in $item.Rows){
            $left=100-[double]$line.Pct
            $weekly=$line.Name -eq '7일'
            if($left -lt 5 -or (!$weekly -and $left -lt 10)){$score=-1;break}
            if($weekly -and $line.Reset){$left/= [math]::Max(0.5,([datetimeoffset]$line.Reset-[datetimeoffset]::Now).TotalDays)}
            $score=[math]::Min([double]$score,$left)
        }
        if($score -gt $high){$high=$score;$best=$rec}
    }
    return $best
}
function Save-State {
    $snapshot=@{}
    $legacy=@{AgQuotaVersion=1;Pick='none';AgCli=''}
    $winner=Get-Recommendation
    foreach($rec in $A){
        $key=$rec.id;$item=$S.data[$key]
        if(!$item.Rows){continue}
        $snapshot[$key]=@{Rows=$item.Rows;Extra=$item.Extra;Checked=$item.Checked;Plan=$item.Plan}
        if(!$S.links -or $rec.hidden -or $item.Fail){continue}
        $tag=$S.links.$key.key
        if($tag -match '^(claude|personal|business|ag_[a-z0-9_-]+)\z'){
            $legacy[$tag]=@{Rows=$item.Rows;At=([string]$item.Checked -split ' ')[-1];Note=$item.Note;Stale=$false}
            if($winner.id -eq $key){$legacy.Pick=$tag}
        }
    }
    try{
        Write-State $cachePath $snapshot
        if($S.links -and !$TestUI){
            Write-State (Join-Path $env:APPDATA 'claude-usage-widget-cache.json') $legacy
        }
    }catch{if($TestUI){throw}}
}
# 별칭이 비었거나 서비스 이름과 같으면 서비스 이름만 쓴다
function Get-Label($rec){
    if(!$rec.alias -or $rec.alias -eq $names[$rec.service]){return $names[$rec.service]}
    "$($names[$rec.service]) · $($rec.alias)"
}
function Build-PickMenu {
    $menu=$mini.ContextMenu.Items[4]
    $menu.Items.Clear()
    $options=[ordered]@{off='끄기';auto='자동 추천'}
    foreach($rec in $A){
        if(!$rec.hidden -and $rec.service -ne 'Claude'){$options[$rec.id]=Get-Label $rec}
    }
    foreach($key in $options.Keys){
        $opt=New-Object Windows.Controls.MenuItem
        $opt.Header=$options[$key];$opt.Tag=$key;$opt.IsCheckable=$true;$opt.IsChecked=$S.pick -eq $key
        $opt.Add_Click({param($sender,$event)
            $S.pick=$sender.Tag
            Write-State $pickPath @{choice=$S.pick}
            Save-State
            Draw-Mini
        })
        [void]$menu.Items.Add($opt)
    }
}
function Get-Delay($rec,$failure){
    $key=$rec.id
    if(!$failure){$S.retries.Remove($key);return 120}
    $delay=120
    $reason=switch -Regex ($failure){
        '^조회 제한' {$delay=300;'429';break}
        '^인증 갱신 대기' {$delay=300;'refresh-pending';break}
        '인증 거절|401' {'401';break}
        '접근 거절|403' {'403';break}
        '로그인|인증' {'login';break}
        '조회 실패|통신|서버 오류|시간 초과' {
            $delay=@(15,30,120)[[int]$S.retries[$key]]
            $S.retries[$key]=[math]::Min(2,1+[int]$S.retries[$key])
            if($failure -match '시간 초과'){'timeout'}else{'network/provider'}
            break
        }
        default {'configuration/response'}
    }
    try{
        $log=Join-Path $dir 'connection.log'
        if((Test-Path $log) -and (Get-Item $log).Length -gt 65536){[IO.File]::WriteAllText($log,'')}
        Add-Content $log "$(Get-Date -Format s) $($rec.service) $($key.Substring(0,6)) $reason retry=$delay" -Encoding UTF8
    }catch{}
    return $delay
}
function Remove-WidgetLogin($rec){
    $key=$rec.id
    if($key -notmatch '^[a-f0-9]{32}\z' -or ($S.links -and $S.links.$key)){throw 'protected'}
    $paths=@{Claude='.credentials.json';GPT='auth.json';Anti='.gemini\antigravity-cli\antigravity-oauth-token'}
    $target=$dir
    foreach($part in @($key)+($paths[$rec.service] -split '\\')){
        $target=Join-Path $target $part
        if(!(Test-Path -LiteralPath $target)){return}
        if((Get-Item -Force -LiteralPath $target).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'link'}
    }
    if(Test-Path -LiteralPath $target -PathType Leaf){Remove-Item -LiteralPath $target -ErrorAction Stop}
}
