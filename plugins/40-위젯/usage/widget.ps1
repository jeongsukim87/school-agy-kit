param([switch]$TestUI)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName PresentationFramework
$dir=Join-Path $env:LOCALAPPDATA SchoolAIUsage
if ($TestUI) {$dir=Join-Path $env:TEMP ([guid]::NewGuid().ToString('N'))}
[void][IO.Directory]::CreateDirectory($dir)
$file=Join-Path $dir accounts.json
$provider=Join-Path $PSScriptRoot provider.ps1
$A=New-Object Collections.ArrayList
function Read-List {
    if(!(Test-Path $file)){return}
    foreach($saved in (Get-Content $file -Raw -Encoding UTF8|ConvertFrom-Json).accounts){
        if ($saved.id -isnot [string] -or $saved.service -isnot [string] -or $saved.id -notmatch '^[0-9a-f]{32}\z' -or $saved.service -notin 'Claude','GPT','Anti' -or $saved.id -in $A.id){throw '저장된 계정 목록을 확인하세요.'}
        [void]$A.Add($saved)
    }
}
Read-List
$S=@{mode='setup';service='';editing='';data=@{};next=@{};jobs=@{};login=@{}}
$names=[ordered]@{Claude='Claude';GPT='GPT';Anti='Antigravity'}
$colors=@{Claude='#C7522B';GPT='#087F70';Anti='#5464CC'}
$ink='#182738';$muted='#53667B';$blue='#2555BB'
$w=[Windows.Markup.XamlReader]::Parse(@"
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" Title="AI 사용량" Width="532" SizeToContent="Height" WindowStartupLocation="CenterScreen" ResizeMode="NoResize" FontFamily="Malgun Gothic" Background="#F4F6FA" UseLayoutRounding="True">
<Window.Resources>
<Style TargetType="Button"><Setter Property="Cursor" Value="Hand"/><Setter Property="Padding" Value="13,9"/><Setter Property="FontWeight" Value="SemiBold"/><Setter Property="Template"><Setter.Value><ControlTemplate TargetType="Button"><Border Background="{TemplateBinding Background}" Padding="{TemplateBinding Padding}" CornerRadius="7"><ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/></Border><ControlTemplate.Triggers><Trigger Property="IsMouseOver" Value="True"><Setter Property="Opacity" Value="0.78"/></Trigger><Trigger Property="IsKeyboardFocused" Value="True"><Setter Property="Opacity" Value="0.74"/></Trigger></ControlTemplate.Triggers></ControlTemplate></Setter.Value></Setter></Style>
</Window.Resources>
<ScrollViewer VerticalScrollBarVisibility="Auto" MaxHeight="700"><StackPanel Name="root" Margin="24,20,24,24"/></ScrollViewer></Window>
"@)
$root=$w.FindName('root')
function Put($parent,$child){[void]$parent.Children.Add($child)}
function Caption($parent,$value,$size=13,$color=$ink,$bold=$false){
    $t=New-Object Windows.Controls.TextBlock
    $t.Text=$value;$t.FontSize=$size;$t.Foreground=$color;$t.TextWrapping='Wrap';$t.Margin='0,2,0,4'
    if($bold){$t.FontWeight='Bold'}
    Put $parent $t
}
function Row($parent){
    $r=New-Object Windows.Controls.StackPanel
    $r.Orientation='Horizontal';$r.Margin='0,5,0,3';Put $parent $r;return $r
}
function Card {
    $b=New-Object Windows.Controls.Border
    $b.Background='White';$b.Padding='16,12,16,12';$b.CornerRadius='12';$b.Margin='0,7,0,0'
    $b.Child=New-Object Windows.Controls.StackPanel;Put $root $b;return $b.Child
}
function Btn($parent,$title,$cmd,$tag='',$color='#E5ECF8',$fg=$blue){
    $b=New-Object Windows.Controls.Button
    $b.Content=$title;$b.Tag=@{cmd=$cmd;value=$tag};$b.Background=$color;$b.Foreground=$fg;$b.Margin='0,0,6,0'
    $b.Add_Click({param($sender,$event) Invoke-Choice $sender.Tag.cmd $sender.Tag.value})
    Put $parent $b
}
function Save-List {
    @{accounts=$A.ToArray()}|ConvertTo-Json -Depth 5|Set-Content "$file.tmp" -Encoding UTF8
    if(Test-Path $file){[IO.File]::Replace("$file.tmp",$file,[NullString]::Value)}else{[IO.File]::Move("$file.tmp",$file)}
}
function Refresh-Window {
    $root.Children.Clear()
    $compact=$S.mode -eq 'widget'
    $w.Topmost=$compact
    $w.Width=if($compact){352}else{532}
    Caption $root 'AI   /   사용량' 12 $blue $true
    if($S.mode -eq 'add'){
        $k=$S.service
        $editing=[bool]$S.editing
        $same=@($A|Where-Object service -eq $k)
        $label=if($editing){'별칭 변경'}else{'계정 연결'}
        Caption $root "$($names[$k])  $label" 23 $ink $true
        $p=Card
        $hint=if($same.Count){'다른 계정과 구분할 별칭을 입력하세요.'}else{'별칭은 나중에 바꿀 수 있어요.'}
        Caption $p $hint 14
        $S.box=New-Object Windows.Controls.TextBox
        $S.box.MaxLength=14;$S.box.FontSize=16;$S.box.Padding='8';$S.box.Margin='0,6,0,8'
        $S.box.Text=if($editing){($A|Where-Object id -eq $S.editing).alias}elseif(!$same.Count){$names[$k]}else{''}
        Put $p $S.box
        Caption $p '예시   개인용 · 업무용 · 두 번째 계정' 12 $muted
        if(!$editing){
            $guide=switch($k){GPT{'로그인할 때 개인 또는 비즈니스 작업 공간을 선택하세요. 연결 후 유형이 자동으로 표시됩니다.'}Claude{'Claude Code를 통해 개인 계정으로 로그인하세요.'}Anti{'Google에서 사용할 개인 계정을 선택하세요. Windows 파일 암호화(EFS)가 필요합니다.'}}
            Caption $root $guide 13 $muted
            Caption $root '로그인 정보는 이 PC의 사용자 폴더에 계정별로 저장됩니다.' 12 $muted
        }
        $r=Row $root
        Btn $r $(if($editing){'저장'}else{'로그인 계속'}) save '' $blue White
        Btn $r '취소' setup
        $S.box.SelectAll();[void]$S.box.Focus();return
    }
    if(!$compact){
        Caption $root $(if($A.Count){'계정 관리'}else{'어떤 AI를 사용하시나요?'}) 23 $ink $true
        Caption $root '사용할 서비스만 연결하세요. 같은 서비스도 여러 번 추가할 수 있어요.' 13 $muted
        foreach($k in $names.Keys){
            $p=Card
            $r=Row $p
            $left=New-Object Windows.Controls.StackPanel;$left.Width=290;Put $r $left
            Caption $left $names[$k] 17 $colors[$k] $true
            Caption $left $(if($k -eq 'GPT'){'개인 · 비즈니스    /    Codex CLI'}elseif($k -eq 'Claude'){'개인    /    Claude Code'}else{'개인    /    Antigravity CLI'}) 12 $muted
            Btn $r $(if(@($A|Where-Object service -eq $k).Count){'+ 계정 추가'}else{'로그인'}) add $k $colors[$k] White
            foreach($entry in $A|Where-Object service -eq $k){Show-Entry $entry $p}
        }
        if($A.Count){Btn (Row $root) '위젯 보기' widget '' $blue White}
        else{Caption $root '계정을 하나 연결하면 위젯을 시작할 수 있습니다.' 12 $muted}
    }else{
        Btn (Row $root) '계정 관리' setup
        foreach($entry in $A){Show-Entry $entry (Card)}
        Btn (Row $root) '새로고침' refresh
    }
}
function Show-Entry($entry,$p){
    $id=$entry.id;$k=$entry.service;$data=$S.data[$id]
    $plan=if($data.Plan){" · $($data.Plan)"}else{''}
    $display=if($S.mode -eq 'widget' -and $entry.alias -ne $names[$k]){"$($names[$k]) · $($entry.alias)"}else{$entry.alias}
    Caption $p "$display$plan"  15 $colors[$k] $true
    if($S.login[$id]){Caption $p '브라우저에서 로그인해 주세요.'}
    elseif($data.Rows){
        if($data.Fail){Caption $p "$($data.Fail) · 이전 기록" 12 '#9F440A'}
        Caption $p ("{0} 조회" -f $data.Checked) 11 $muted
        foreach($line in $data.Rows){
            $pct=[math]::Max(0,[math]::Min(100,[double]$line.Pct))
            $rt=''
            if($line.Reset){
                $kst=[timespan]::FromHours(9);$dt=([datetimeoffset]$line.Reset).ToOffset($kst);$now=[datetimeoffset]::UtcNow.ToOffset($kst)
                $rt=if($dt -le $now){'초기화됨'}elseif($dt.Date -eq $now.Date){$dt.ToString('HH:mm')}else{$dt.ToString('MM/dd')}
            }
            Caption $p ("{0}     {1:N0}% 사용       {2}" -f $line.Name,$pct,$rt) 12
            $bar=New-Object Windows.Controls.ProgressBar;$bar.Height=6;$bar.Value=$pct;$bar.Foreground=$colors[$k];$bar.Margin='0,0,0,6';Put $p $bar
        }
    }else{Caption $p $(if($data.Fail){$data.Fail}else{'조회 중…'}) 12 $muted}
    if($S.mode -eq 'setup'){
        $r=Row $p
        Btn $r '별칭 변경' edit $id
        if(!$S.login[$id]){Btn $r '다시 로그인' login $id;Btn $r '목록에서 빼기' remove $id '#FAEBEE' '#AE3048'}
    }
}
function Invoke-Choice($cmd,$value){
    $entry=$A|Where-Object id -eq $value
    switch($cmd){
        add {$S.service=$value;$S.editing='';$S.mode='add'}
        edit {$S.editing=$value;$S.service=$entry.service;$S.mode='add'}
        save {
            $alias=$S.box.Text.Trim()
            if(!$alias -or @($A|Where-Object {$_.id -ne $S.editing -and $_.alias -eq $alias}).Count){
                [void][Windows.MessageBox]::Show($w,'겹치지 않는 별칭을 입력하세요.');return
            }
            if($S.editing){($A|Where-Object id -eq $S.editing).alias=$alias}
            else{
                $new=[pscustomobject]@{id=[guid]::NewGuid().ToString('N');service=$S.service;alias=$alias}
                [void]$A.Add($new)
            }
            Save-List
            $S.mode='setup'
            if(!$S.editing){Invoke-Choice login $new.id;return}
        }
        login {
            if($S.login[$value]){return}
            if($S.jobs[$value]){Remove-Job $S.jobs[$value] -Force;$S.jobs.Remove($value)}
            $S.data.Remove($value)
            if(!$TestUI){
                $S.login[$value]=Start-Process "$PSHOME\powershell.exe" -ArgumentList ('-NoProfile -ExecutionPolicy Bypass -File "'+$provider+'" '+$entry.service+' '+$entry.id+' -login') -PassThru
            }
        }
        remove {
            if(!$TestUI -and [Windows.MessageBox]::Show($w,'목록에서 빼면 사용량 조회가 중지됩니다. 이 PC에 저장된 로그인 파일은 남습니다. 계속할까요?','계정 관리','YesNo') -ne 'Yes'){return}
            if($S.jobs[$value]){Remove-Job $S.jobs[$value] -Force;$S.jobs.Remove($value)}
            $A.Remove($entry);Save-List
        }
        setup {$S.mode='setup'}
        widget {$S.mode='widget'}
        refresh {$S.next.Clear()}
    }
    Refresh-Window
}
function Check-Accounts {
    $changed=$false
    foreach($entry in $A){
        $id=$entry.id
        if($S.login[$id]){
            if(!$S.login[$id].HasExited){continue}
            $S.login.Remove($id);$S.next.Remove($id);$changed=$true
        }
        $job=$S.jobs[$id]
        if($job){
            if($job.State -in 'Running','NotStarted' -and $job.PSBeginTime -gt (Get-Date).AddSeconds(-75)){continue}
            try {$data=Receive-Job $job -ErrorAction Stop|ConvertFrom-Json -ErrorAction Stop}catch{$data=$null}
            Remove-Job $job -Force;$S.jobs.Remove($id)
            if(!$data){$data=@{Fail='조회 실패 · 다시 로그인하거나 새로고침하세요.'}}
            if($data.Rows){
                $data|Add-Member Checked (Get-Date -Format 'MM/dd HH:mm')
            } elseif($S.data[$id].Rows){
                $data=@{Fail=$data.Fail;Rows=$S.data[$id].Rows;Plan=$S.data[$id].Plan;Checked=$S.data[$id].Checked}
            }
            $S.data[$id]=$data
            $S.next[$id]=(Get-Date).AddSeconds($(if($data.Fail -like '조회 제한*'){300}else{120}))
            $changed=$true
        }
        if($S.next[$id] -gt (Get-Date) -or $S.jobs.Count -ge 3){continue}
        $S.jobs[$id]=Start-Job -ScriptBlock {param($path,$k,$key) & $path $k $key} -ArgumentList $provider,$entry.service,$id
    }
    if($changed -and $S.mode -ne 'add'){Refresh-Window}
}
if ($TestUI){
    Refresh-Window
    foreach($k in 'Claude','GPT','Anti'){
        foreach($n in 1,2){Invoke-Choice add $k;$S.box.Text="$k$n";Invoke-Choice save}
    }
    if($A.Count -ne 6 -or @($A.id|Select-Object -Unique).Count -ne 6){throw 'IDs'}
    $first=$A[0].id;Invoke-Choice edit $first;$S.box.Text='개인';Invoke-Choice save
    if($A[0].id -ne $first -or $A[0].alias -ne '개인'){throw 'rename'}
    $S.data[$first]=@{Rows=@(@{Name='7일';Pct=30;Reset=[datetimeoffset]::Now.AddHours(2)})}
    Invoke-Choice widget
    Invoke-Choice setup
    Invoke-Choice remove $first
    if((Get-Content $file -Raw -Encoding UTF8|ConvertFrom-Json).accounts.Count -ne 5){throw 'delete'}
    $A.Clear();Read-List
    if ($A.Count -ne 5){throw 'reload'}
    $A.Clear(); Refresh-Window
    $w.Show();$w.UpdateLayout()
    $bmp=New-Object Windows.Media.Imaging.RenderTargetBitmap ([int]$w.Content.ActualWidth),([int]$w.Content.ActualHeight),96,96,([Windows.Media.PixelFormats]::Pbgra32)
    $w.Content.Background=$w.Background;$bmp.Render($w.Content)
    $enc=New-Object Windows.Media.Imaging.PngBitmapEncoder
    $enc.Frames.Add([Windows.Media.Imaging.BitmapFrame]::Create($bmp))
    $stream=[IO.File]::Create((Join-Path $env:TEMP 'school-ai-widget-test.png'))
    $enc.Save($stream);$stream.Close();$w.Close()
    'PASS';return
}
$single=New-Object Threading.Mutex($false,'Local\SchoolAIUsage')
if(!$single.WaitOne(0)){[void][Windows.MessageBox]::Show('이미 사용량 위젯이 열려 있습니다.');return}
if($A.Count){$S.mode='widget'}
Refresh-Window
$timer=New-Object Windows.Threading.DispatcherTimer
$timer.Interval=[timespan]::FromSeconds(1)
$timer.Add_Tick({Check-Accounts})
$timer.Start()
try{[void]$w.ShowDialog()}finally{$timer.Stop();foreach($j in $S.jobs.Values){Remove-Job $j -Force}}
