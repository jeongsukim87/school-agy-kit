# 한도에 걸려 끊긴 작업을 모아 보여 주고, 채워지면 알리거나 이어 한다. widget.ps1 이 불러 쓴다.
# 안티그래비티 앱의 대화는 읽기만 한다. 목록과 기록은 이 컴퓨터의 SchoolAIUsage\resume 에만 둔다.
$R=@{code=(Join-Path $PSScriptRoot 'resume_jobs.py');dir=(Join-Path $dir 'resume');view=$null;stamp=$null;next=[datetime]::MinValue;job=$null;win=$null;line=$null;seen=@{};first=$true}
$R.say='사용량이 다 차서 멈췄던 작업을 끊긴 곳부터 이어서 해 줘. 이미 끝낸 일은 먼저 확인하고 되풀이하지 마.'
function Find-ResumePython {
    $roots=@()
    try{$roots+=[IO.File]::ReadAllText((Join-Path $env:LOCALAPPDATA 'SchoolWidgetLauncher\root.txt')).Trim()}catch{}
    $desk=[Environment]::GetFolderPath('DesktopDirectory')
    if($desk){$roots+=(Join-Path $desk 'Anti_obsidian'),(Join-Path $desk 'obsidian')}
    foreach($root in $roots){
        if(!$root){continue}
        $exe=Join-Path $root '.venv\Scripts\pythonw.exe'
        if(Test-Path -LiteralPath $exe -PathType Leaf){return $exe}
    }
    # 윈도우의 WindowsApps 파이썬은 스토어를 여는 빈 껍데기일 수 있어 뺀다
    return (Get-Command pythonw.exe -All -ErrorAction SilentlyContinue|Where-Object {$_.Source -notlike '*\WindowsApps\*'}|Select-Object -First 1).Source
}
function Write-ResumeLog($text){try{Add-Content (Join-Path $R.dir 'log.txt') "$(Get-Date -Format 'MM-dd HH:mm:ss') 화면 $text" -Encoding UTF8}catch{}}
function Start-ResumeJob($words){Start-Process $R.python -ArgumentList ('-X utf8 "'+$R.code+'" '+$words) -WindowStyle Hidden -PassThru}
function Format-ResumeTime($sec){
    $t=[DateTimeOffset]::FromUnixTimeSeconds([long]$sec).ToOffset([timespan]::FromHours(9))
    $day=if($t.Date -eq [DateTimeOffset]::UtcNow.ToOffset([timespan]::FromHours(9)).Date){''}else{$t.ToString('M\/d ')}
    return $day+$t.ToString('HH\:mm')
}
function Get-ResumeTasks {@($R.view.tasks|Where-Object {$_})}
function Get-ResumeSummary {
    $all=Get-ResumeTasks
    $run=@($all|Where-Object status -eq 'running').Count
    $wait=@($all|Where-Object status -eq 'reserved'|Sort-Object due)
    $stop=@($all|Where-Object status -eq 'found').Count
    $ready=@($all|Where-Object status -eq 'ready').Count
    $fail=@($all|Where-Object status -eq 'failed').Count
    $done=@($all|Where-Object status -eq 'done').Count
    if($ready){return @{text="✔ 채워졌어요 · 이어서 하기 $($ready)건  ›";color=$S.good}}
    if($run){return @{text='▶ 이어서 하는 중  ›';color=$S.good}}
    if($wait.Count){return @{text="⏰ $($wait.Count)건 예약 · $(Format-ResumeTime ($wait[0].due+120))  ›";color=$S.accent}}
    if($fail){return @{text="! 이어 하지 못함 $($fail)건  ›";color=$S.warning}}
    if($stop){return @{text="⏸ 끊긴 작업 $($stop)건  ›";color=$S.warning}}
    if($done){return @{text="✔ 이어서 끝냄 $($done)건  ›";color=$S.good}}
}
function Add-ResumeLine {
    $R.line=$null
    $sum=Get-ResumeSummary
    if(!$sum){return}
    $box=New-Object Windows.Controls.Border
    $box.Margin='0,4,6,2';$box.Padding='6,3,6,3';$box.CornerRadius='5';$box.Cursor='Hand'
    $box.Background=if($S.light){'#14000000'}else{'#1CFFFFFF'}
    $box.ToolTip='누르면 한도에 걸려 끊긴 작업을 보고 예약할 수 있어요'
    $t=New-Object Windows.Controls.TextBlock
    $t.Text=$sum.text;$t.FontSize=11;$t.FontWeight='Medium';$t.Foreground=$sum.color
    $box.Child=$t;[void]$stack.Children.Add($box);$R.line=$box
}
function Add-ResumeButton($row,$title,$action,$id,$main){
    $b=New-Object Windows.Controls.Button
    $b.Content=$title;$b.Tag=@{action=$action;id=$id};$b.Margin='0,0,6,0';$b.Cursor='Hand'
    if($main){$b.Background=$blue;$b.Foreground='White'}else{$b.Background='#E5ECF8';$b.Foreground=$blue}
    $b.Add_Click({param($sender,$event)
        try{
            $tag=$sender.Tag
            if($tag.action -eq 'open'){
                $file=(Get-ResumeTasks|Where-Object id -eq $tag.id).result
                if($file -and (Test-Path -LiteralPath $file)){Start-Process notepad.exe ('"'+$file+'"')}
                return
            }
            if($tag.action -eq 'copy'){
                [Windows.Clipboard]::SetText($R.say);$sender.Content='복사됨 ✓'
                return
            }
            $sender.IsEnabled=$false
            [void](Start-ResumeJob "$($tag.action) $($tag.id)").WaitForExit(8000)
            $R.next=[datetime]::MinValue
            Read-ResumeView
        }catch{Write-ResumeLog "단추 $($_.Exception.Message)"}
    })
    [void]$row.Children.Add($b)
}
function Draw-ResumeWindow {
    $body=$R.win.FindName('body');$body.Children.Clear()
    Caption $body '끊긴 작업' 22 $ink $true
    Caption $body '사용량 한도에 걸려 멈춘 작업이에요. 단추를 누른 것만 챙깁니다.' 13 $muted
    $all=Get-ResumeTasks
    if(!$all.Count){Caption $body '지금은 끊긴 작업이 없어요.' 14}
    foreach($task in $all){
        $card=New-Object Windows.Controls.Border
        $card.Background='White';$card.Padding='16,12,16,12';$card.CornerRadius='12';$card.Margin='0,8,0,0'
        $p=New-Object Windows.Controls.StackPanel;$card.Child=$p;[void]$body.Children.Add($card)
        $name=switch($task.tool){codex{'코덱스'}app{'안티그래비티 앱'}default{'안티그래비티 명령(agy)'}}
        $from=''
        Caption $p "$name$from" 12 $(if($task.tool -eq 'codex'){$colors.GPT}else{$colors.Anti}) $true
        Caption $p $task.title 15 $ink $true
        $full=[DateTimeOffset]::UtcNow.ToUnixTimeSeconds() -ge $task.due
        $when="$(Format-ResumeTime $task.ended)에 멈춤"
        $info=switch($task.status){
            found {if($full){"$when · 지금은 채워졌어요"}else{"$when · $(Format-ResumeTime $task.due)에 채워져요"}}
            ready {'✔ 채워졌어요. 아래 단추로 문장을 복사해, 안티그래비티의 이 대화에 붙여 넣으세요'}
            reserved {if(!$task.auto){"⏰ $(Format-ResumeTime ($task.due+120))쯤 알려 드려요"}elseif($full){'⏰ 곧 시작해요'}else{"⏰ 예약됨 · $(Format-ResumeTime ($task.due+120))쯤 이어서 시작해요"}}
            running {"▶ 이어서 하는 중 · $(Format-ResumeTime $task.started) 시작"}
            done {"✔ 이어서 끝냄 · $(Format-ResumeTime $task.finished)"}
            failed {"! $($task.note)"}
        }
        Caption $p $info 13 $(if($task.status -eq 'failed'){'#9F440A'}elseif($task.status -eq 'found'){$muted}else{$blue})
        if($task.status -eq 'reserved' -and $task.note){Caption $p $task.note 12 $muted}
        $row=New-Object Windows.Controls.StackPanel;$row.Orientation='Horizontal';$row.Margin='0,6,0,0'
        switch($task.status){
            found {
                if($task.auto){Add-ResumeButton $row $(if($full){'지금 이어서'}else{'채워지면 이어서'}) reserve $task.id $true}
                elseif($full){Add-ResumeButton $row '이어서 할 문장 복사' copy $task.id $true}
                else{Add-ResumeButton $row '채워지면 알려 주기' reserve $task.id $true}
            }
            ready {Add-ResumeButton $row '이어서 할 문장 복사' copy $task.id $true}
            failed {Add-ResumeButton $row '다시 예약' reserve $task.id $true}
            reserved {Add-ResumeButton $row $(if($task.auto){'예약 취소'}else{'알림 취소'}) cancel $task.id $false}
        }
        if($task.result -and $task.status -in 'done','failed'){Add-ResumeButton $row '결과 보기' open $task.id ($task.status -eq 'done')}
        if($task.status -in 'found','ready','done','failed'){Add-ResumeButton $row '목록에서 빼기' hide $task.id $false}
        if($row.Children.Count){[void]$p.Children.Add($row)}
    }
    Caption $body '컴퓨터와 이 위젯이 켜져 있어야 해요. 스스로 이어 하는 일도 나이스·에듀파인 상신이나 메시지 보내기는 하지 않아요.' 12 $muted
}
function Show-ResumeWindow {
    if($R.win){[void]$R.win.Activate();return}
    $R.win=[Windows.Markup.XamlReader]::Parse(@"
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" Title="끊긴 작업 이어서 하기" Width="470" SizeToContent="Height" WindowStartupLocation="CenterScreen" ResizeMode="NoResize" FontFamily="Malgun Gothic" Background="#F4F6FA" UseLayoutRounding="True">
<ScrollViewer VerticalScrollBarVisibility="Auto" MaxHeight="680"><StackPanel Name="body" Margin="22,16,22,20"/></ScrollViewer></Window>
"@)
    foreach($key in $w.Resources.Keys){$R.win.Resources.Add($key,$w.Resources[$key])}
    $R.win.Add_Closed({$R.win=$null})
    Draw-ResumeWindow
    $R.win.Show();[void]$R.win.Activate()
}
function Show-ResumeNotice($title,$text){
    try{
        if(!$R.tray){$R.tray=New-Object Windows.Forms.NotifyIcon;$R.tray.Icon=[Drawing.SystemIcons]::Information;$R.tray.Text='끊긴 작업 이어서 하기'}
        $R.tray.Visible=$true;$R.trayOff=(Get-Date).AddSeconds(20)
        $R.tray.ShowBalloonTip(10000,$title,$text,'Info')
    }catch{Write-ResumeLog "알림 $($_.Exception.Message)"}
}
function Read-ResumeView {
    $file=Join-Path $R.dir 'view.json'
    $stamp=[IO.File]::GetLastWriteTimeUtc($file)
    if($stamp -eq $R.stamp){return}
    try{$new=[IO.File]::ReadAllText($file,[Text.Encoding]::UTF8)|ConvertFrom-Json}catch{return}
    $R.stamp=$stamp
    $before=(Get-ResumeTasks|ForEach-Object {"$($_.id)$($_.status)$($_.due)$($_.title)$($_.note)"}) -join '|'
    $R.view=$new
    foreach($task in Get-ResumeTasks){
        $was=$R.seen[$task.id];$R.seen[$task.id]=$task.status
        if($R.first -or $was -eq $task.status){continue}
        if($task.status -eq 'ready'){Show-ResumeNotice '사용량이 채워졌어요' "$($task.title) · 위젯을 눌러 이어서 할 문장을 복사하세요"}
        if($task.status -eq 'running'){Show-ResumeNotice '끊긴 작업을 이어서 시작했어요' $task.title}
        if($task.status -eq 'done'){Show-ResumeNotice '이어서 끝냈어요' $task.title}
        if($task.status -eq 'failed'){Show-ResumeNotice '이어 하지 못했어요' "$($task.title) · $($task.note)"}
    }
    $R.first=$false
    $after=(Get-ResumeTasks|ForEach-Object {"$($_.id)$($_.status)$($_.due)$($_.title)$($_.note)"}) -join '|'
    if($before -ne $after){if($S.mode -eq 'widget'){Draw-Mini};if($R.win){Draw-ResumeWindow}}
}
function Install-Resume {
    $item=New-Object Windows.Controls.MenuItem
    $item.Header='끊긴 작업 이어서 하기…'
    $item.Add_Click({try{Show-ResumeWindow}catch{Write-ResumeLog "창 $($_.Exception.Message)"}})
    $mini.ContextMenu.Items.Insert($mini.ContextMenu.Items.Count-2,$item)
    # 위젯은 왼쪽 클릭을 모두 «끌기» 로 받는다 → 끌지 않고 뗀 자리가 우리 줄이면 창을 연다
    $mini.AddHandler([Windows.UIElement]::PreviewMouseLeftButtonUpEvent,[Windows.Input.MouseButtonEventHandler]{param($sender,$e)
        try{
            if($S.moved -or $S.folded -or !$R.line){return}
            $at=$e.GetPosition($R.line)
            if($at.X -ge 0 -and $at.Y -ge 0 -and $at.X -le $R.line.ActualWidth -and $at.Y -le $R.line.ActualHeight){Show-ResumeWindow}
        }catch{Write-ResumeLog "클릭 $($_.Exception.Message)"}
    },$true)
    $R.ready=$true
}
$resumeTimer=New-Object Windows.Threading.DispatcherTimer
$resumeTimer.Interval=[timespan]::FromSeconds(2)
$resumeTimer.Add_Tick({
    try{
        if($R.trayOff -and (Get-Date) -gt $R.trayOff){$R.tray.Visible=$false;$R.trayOff=$null}
        if((!$R.job -or $R.job.HasExited) -and (Get-Date) -ge $R.next){$R.next=(Get-Date).AddSeconds(60);$R.job=Start-ResumeJob 'tick'}
        Read-ResumeView
    }catch{Write-ResumeLog "$($_.Exception.Message) $($_.InvocationInfo.ScriptLineNumber)"}
})
function Start-Resume {
    $R.python=Find-ResumePython
    if(!$R.python){return}   # 업무 폴더가 아직 없으면 조용히 쉰다
    [void][IO.Directory]::CreateDirectory($R.dir)
    Install-Resume
    $resumeTimer.Start()
}
function Stop-Resume {
    $resumeTimer.Stop()
    if($R.tray){$R.tray.Dispose()}
}
