param([switch]$TestUI,[ValidatePattern('^[a-f0-9]{32}\z')][string]$ReadyId)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName PresentationFramework,System.Windows.Forms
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
. (Join-Path $PSScriptRoot 'state.ps1')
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
$mini=[Windows.Markup.XamlReader]::Parse(@"
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" Title="AI 사용량 위젯" WindowStyle="None" ResizeMode="NoResize" ShowInTaskbar="False" Width="244" SizeToContent="Height" Background="Transparent" AllowsTransparency="True" Topmost="True" FontFamily="Malgun Gothic" UseLayoutRounding="True">
<Window.ContextMenu><ContextMenu><MenuItem Header="지금 새로고침"/><MenuItem Header="계정 관리…"/><MenuItem Header="표시할 계정"/>
<MenuItem Header="위젯 크기"/>
<MenuItem Header="AI 업무 분담"/><MenuItem Header="업데이트 확인"/><MenuItem Header="배경색"/><Separator/><MenuItem Header="끄기"/></ContextMenu></Window.ContextMenu>
<Border CornerRadius="8" Background="#F718181B" Padding="0,5">
<DockPanel>
<Border Name="grip" DockPanel.Dock="Top" Height="10" Background="Transparent" Cursor="SizeAll" ToolTip="어디든 잡고 끌어서 이동">
<Border Name="gripLine" Width="38" Height="4" CornerRadius="2" VerticalAlignment="Center" HorizontalAlignment="Center">
<Border.Style><Style TargetType="Border"><Setter Property="Opacity" Value="0.60"/><Style.Triggers><DataTrigger Binding="{Binding IsMouseOver, ElementName=grip}" Value="True"><Setter Property="Opacity" Value="1"/></DataTrigger></Style.Triggers></Style></Border.Style>
</Border>
</Border>
<Button Name="foldButton" DockPanel.Dock="Right" Width="20" MinHeight="26" Cursor="Hand" ToolTip="클릭하면 접기 · 끌어서 이동" Content="▶">
<Button.Template><ControlTemplate TargetType="Button">
<Border Name="surface" Background="Transparent" CornerRadius="8">
<ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center" TextElement.Foreground="{TemplateBinding Foreground}" TextElement.FontSize="11"/>
</Border>
<ControlTemplate.Triggers><Trigger Property="IsMouseOver" Value="True"><Setter TargetName="surface" Property="Background" Value="#20FFFFFF"/></Trigger></ControlTemplate.Triggers>
</ControlTemplate></Button.Template>
</Button>
<ScrollViewer Name="usageScroll" Margin="7,0,0,0" VerticalScrollBarVisibility="Auto" HorizontalScrollBarVisibility="Disabled"><StackPanel Name="accounts"/></ScrollViewer></DockPanel></Border>
</Window>
"@)
$grip=$mini.FindName('grip')
$gripLine=$mini.FindName('gripLine')
$stack=$mini.FindName('accounts')
$usageScroll=$mini.FindName('usageScroll')
$foldButton=$mini.FindName('foldButton')
$chip=[Windows.Markup.XamlReader]::Parse(@"
<Grid xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" Width="96" Height="28" IsHitTestVisible="False">
<Ellipse Width="7" Height="7" Fill="#56DBB1" HorizontalAlignment="Left" Margin="10,0,0,0"/>
<TextBlock Text="AI 사용량" Foreground="#F4F4F5" FontFamily="Malgun Gothic" FontWeight="Bold" FontSize="12" HorizontalAlignment="Center" VerticalAlignment="Center"/>
<Path Data="M 5,0 L 1,4 L 5,8" Stroke="#BDC3CE" StrokeThickness="1.5" StrokeLineJoin="Round" HorizontalAlignment="Right" VerticalAlignment="Center" Margin="0,0,10,0"/>
</Grid>
"@)
$foldPath=Join-Path $dir 'fold.json'
$S.folded=$false
$themes=[ordered]@{'검정'='#202024';'남색'='#192D47';'청록'='#123C3C';'자두색'='#39283F';'갈색'='#3C2D28';'로즈'='#692D49';'하늘'='#DEEEFF';'민트'='#D7F5EA';'라벤더'='#ECE4FF';'크림'='#FFF2CE';'살구'='#FFE4D4';'핑크'='#FFDFEC'}
$themePath=Join-Path $dir 'background.json'
$themeMenu=$mini.ContextMenu.Items[6]
function Set-Background($name,[switch]$loading){
    if(!$name -or !$themes.Contains($name)){$name='검정'}
    $mini.Content.Background=$themes[$name]
    $S.light=$mini.Content.Background.Color.R -gt 160
    if($S.light){
        $S.ink='#19182B';$S.hint='#38364B';$S.warning='#90380B';$S.bad='#B0123E';$S.dim='#48465A'
        # 배경색에 맞춰 기본 막대와 빈 트랙의 색조를 맞춘다.
        $tones=@{
            '하늘'=@('#1556A0','#B7D3F0');'민트'=@('#006453','#ACDCCC')
            '라벤더'=@('#573EA0','#CFC3EC');'크림'=@('#365A76','#E3D6AF')
            '살구'=@('#724274','#EAC4B6');'핑크'=@('#753477','#E9BFD6')
        }
        $S.good,$S.track=$tones[$name]
        $S.accent=$S.good
    }else{
        $S.ink='#FAFAFA';$S.hint='#D4D4DF';$S.warning='#FFDA66';$S.accent='#C9DBFF'
        $S.track='#49495B';$S.bad='#FF9CA9';$S.dim='#D4D3DF'
        $S.good=@{'검정'='#64E6AC';'남색'='#89D9FF';'청록'='#78EACB';'자두색'='#DCB7FF';'갈색'='#98E6DA';'로즈'='#FFC2E4'}[$name]
        $S.accent=$S.good
    }
    $foldButton.Foreground=$S.hint
    $gripLine.Background=$S.hint
    $chip.Children[0].Fill=$S.good
    $chip.Children[1].Foreground=$S.ink
    $chip.Children[2].Stroke=$S.hint
    $S.selectedColor=$name
    foreach($item in $colorGrid.Children){
        $item.BorderBrush=if($item.Tag -eq $name){'#475EEF'}else{'Transparent'}
        $item.Content.Visibility=if($item.Tag -eq $name){'Visible'}else{'Hidden'}
    }
    if(!$loading){Write-State $themePath @{name=$name};Draw-Mini}
}
[xml]$paletteXaml=@'
<Popup xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" Placement="MousePoint" StaysOpen="False" AllowsTransparency="True">
  <Border Background="White" BorderBrush="#CFD3DE" BorderThickness="1" CornerRadius="8" Padding="9,8">
    <UniformGrid Columns="6" Name="Colors"/>
  </Border>
</Popup>
'@
$colorPopup=[Windows.Markup.XamlReader]::Load((New-Object Xml.XmlNodeReader $paletteXaml))
$colorGrid=$colorPopup.Child.Child
$themeMenu.Header='배경색…'
$themeMenu.Add_Click({
    [void]$mini.Dispatcher.BeginInvoke([Action]{
        $colorPopup.IsOpen=$true
        foreach($item in $colorGrid.Children){if($item.Tag -eq $S.selectedColor){[void]$item.Focus();break}}
    },[Windows.Threading.DispatcherPriority]::Input)
})
$colorPopup.Child.Add_PreviewKeyDown({param($sender,$event)
    if($event.Key -eq 'Escape'){$colorPopup.IsOpen=$false}
})
foreach($name in $themes.Keys){
    [xml]$dotXml=@'
<Button xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" Width="34" Height="34" Cursor="Hand">
 <Button.Template>
  <ControlTemplate TargetType="Button">
   <Grid Background="Transparent">
    <Ellipse Name="hover" Fill="Transparent" Width="34" Height="34"/>
    <Ellipse Stroke="{TemplateBinding BorderBrush}" StrokeThickness="1.6" Width="31" Height="31"/>
    <Ellipse Fill="{TemplateBinding Background}" Stroke="#20000000" Width="25" Height="25"/>
    <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/>
   </Grid>
   <ControlTemplate.Triggers>
    <Trigger Property="IsMouseOver" Value="True"><Setter TargetName="hover" Property="Fill" Value="#E5E9FB"/></Trigger>
    <Trigger Property="IsKeyboardFocused" Value="True"><Setter TargetName="hover" Property="Fill" Value="#EFF2FA"/></Trigger>
   </ControlTemplate.Triggers>
  </ControlTemplate>
 </Button.Template>
 <Path Data="M 0,5 L 4,9 L 12,0" StrokeThickness="2.2" StrokeLineJoin="Round" Visibility="Hidden"/>
</Button>
'@
    $choice=[Windows.Markup.XamlReader]::Load((New-Object Xml.XmlNodeReader $dotXml))
    $choice.Background=$themes[$name]
    $choice.Content.Stroke=if($choice.Background.Color.R -gt 160){'#202436'}else{'White'}
    $choice.Tag=$name
    $choice.ToolTip=$name
    [Windows.Automation.AutomationProperties]::SetName($choice,$name)
    $choice.Add_Click({param($sender,$event) $colorPopup.IsOpen=$false; Set-Background $sender.Tag})
    [void]$colorGrid.Children.Add($choice)
}
try{$themeName=(Get-Content $themePath -Raw -Encoding UTF8|ConvertFrom-Json).name}catch{$themeName='검정'}
Set-Background $themeName -loading
# 위젯이 있는 화면의 작업 영역. 모니터가 여럿이면 Use-Area 가 그 화면 값으로 바꾼다.
$area=@{}
function Use-Area([double]$x,[double]$y){
    $main=[Windows.SystemParameters]::WorkArea
    $k=[Windows.Forms.Screen]::PrimaryScreen.WorkingArea.Width/$main.Width
    $r=[Windows.Forms.Screen]::FromPoint((New-Object Drawing.Point ([int]($x*$k)),([int]($y*$k)))).WorkingArea
    $area.Left=$r.Left/$k;$area.Top=$r.Top/$k;$area.Right=$r.Right/$k;$area.Bottom=$r.Bottom/$k
    $area.Width=$r.Width/$k;$area.Height=$r.Height/$k
    if($S.scale){$mini.Content.Child.MaxHeight=($area.Height-42)/$S.scale}
}
function Get-ScreenLayout {([Windows.Forms.Screen]::AllScreens|ForEach-Object {$_.WorkingArea.ToString()}) -join ';'}
$S.screens=Get-ScreenLayout
Use-Area 0 0
$mini.Content.Child.MaxHeight=[Math]::Max(80,$area.Height-42)
$w.Content.MaxHeight=[Math]::Min(700,$area.Height-70)
$position=Join-Path $dir 'position.json'
$mini.Left=$area.Right-$mini.Width-14
$mini.Top=$area.Top+14
try {
    $pos=Get-Content $position -Raw -ErrorAction Stop|ConvertFrom-Json
    Use-Area ([double]$pos.x+$mini.Width/2) ([double]$pos.y+20)
    $mini.Left=[Math]::Max($area.Left,[Math]::Min($area.Right-$mini.Width,[double]$pos.x))
    $mini.Top=[Math]::Max($area.Top,[double]$pos.y)
    $S.placed=$true
} catch {}
$mini.Add_SizeChanged({
    if($null -ne $S.foldCenter){
        $mini.Top=[Math]::Max($area.Top,[Math]::Min($area.Bottom-$mini.ActualHeight,$S.foldCenter-$mini.ActualHeight/2))
        if(!$S.folded){$S.foldCenter=$null}
    }elseif(!$S.placed){$mini.Top=$area.Bottom-$mini.ActualHeight-14}
    elseif($mini.Top+$mini.ActualHeight -gt $area.Bottom){$mini.Top=$area.Bottom-$mini.ActualHeight-8}
})
$mini.ContextMenu.Items[0].Add_Click({Invoke-Choice refresh})
$mini.ContextMenu.Items[1].Add_Click({Invoke-Choice setup})
$updateMenu=$mini.ContextMenu.Items[5]
$installed=$PSScriptRoot -eq (Join-Path $env:LOCALAPPDATA 'school-usage-widget\usage')
function Check-Update([switch]$Manual){
    if($TestUI -or !$installed -or $S.updater){return}
    try{
        $ticket=[guid]::NewGuid().ToString('N')
        $S.stopEvent=New-Object Threading.EventWaitHandle $false,AutoReset,"Local\SchoolStop-$ticket"
        $line='-NoProfile -STA -ExecutionPolicy Bypass -WindowStyle Hidden -File "'+$PSScriptRoot+'\update.ps1" -OwnerId '+$PID+' -Ticket '+$ticket
        if($Manual){$line+=' -Manual'}
        $S.updater=Start-Process "$PSHOME\powershell.exe" -WindowStyle Hidden -ArgumentList $line -PassThru
        $updateMenu.IsEnabled=$false
        $updateMenu.Header='업데이트 확인 중…'
    }catch{if($Manual){[void][Windows.MessageBox]::Show('업데이트 확인을 시작하지 못했습니다.')}}
}
if(!$installed){$updateMenu.Visibility='Collapsed'}
$updateMenu.Add_Click({Check-Update -Manual})
$mini.ContextMenu.Items[8].Add_Click({$mini.Close()})
$dockDir=Join-Path $env:LOCALAPPDATA 'SchoolWidgetLauncher'
$dockEntry=Join-Path $dockDir 'dock.pyw'
$dockRoot=Join-Path $dockDir 'root.txt'
$dockMenu=New-Object Windows.Controls.MenuItem
$dockMenu.Header='정렬판 켜기'
$dockMenu.Visibility='Collapsed'
$mini.ContextMenu.Items.Insert(7,$dockMenu)
$mini.ContextMenu.Add_Opened({
    $running=$null
    $active=[Threading.Mutex]::TryOpenExisting('Local\SchoolWidgetDock',[ref]$running)
    if($running){$running.Dispose()}
    $dockMenu.Visibility=if(!$active -and (Test-Path -LiteralPath $dockEntry -PathType Leaf) -and (Test-Path -LiteralPath $dockRoot -PathType Leaf)){'Visible'}else{'Collapsed'}
})
$dockMenu.Add_Click({
    try{
        $dockPython=Join-Path ([IO.File]::ReadAllText($dockRoot).Trim()) '.venv\Scripts\pythonw.exe'
        Start-Process -FilePath $dockPython -ArgumentList ('"'+$dockEntry+'"') -WorkingDirectory $dockDir -WindowStyle Hidden
    }catch{[void][Windows.MessageBox]::Show('정렬판 설치 경로를 확인해 주세요.','위젯 정렬판')}
})
$accountMenu=$mini.ContextMenu.Items[2]
$scaleMenu=$mini.ContextMenu.Items[3]
$scalePath=Join-Path $dir 'scale.json'
function Set-MiniScale([double]$value,[switch]$loading){
    $S.scale=[Math]::Round([Math]::Max(0.7,[Math]::Min(2.0,$value)),2)
    $mini.Content.LayoutTransform=New-Object Windows.Media.ScaleTransform $S.scale,$S.scale
    $mini.Content.Child.MaxHeight=($area.Height-42)/$S.scale
    if($S.folded){
        $k=if($S.chipScale){$S.chipScale}else{1.0}
        $mini.Content.LayoutTransform=New-Object Windows.Media.ScaleTransform $k,$k
        $mini.Width=96*$k
        $mini.Left=$S.foldRight-$mini.Width
    }else{
        $mini.Width=[Math]::Ceiling(244*$S.scale)
        $mini.Left=[Math]::Max($area.Left,[Math]::Min($mini.Left,$area.Right-$mini.Width))
    }
    $scaleMenu.Header='위젯 크기  {0:0}%' -f ($S.scale*100)
    if(!$loading){@{scale=$S.scale}|ConvertTo-Json|Set-Content $scalePath -Encoding UTF8}
}
function Read-MiniScale {
    try {
        $v=(Get-Content $scalePath -Raw -ErrorAction Stop|ConvertFrom-Json -ErrorAction Stop).scale
        if(!$v -or !([double]$v -ge 0.7 -and [double]$v -le 2)){throw 'invalid scale'}
        Set-MiniScale $v -loading
    }catch{Set-MiniScale 1 -loading}
}
$transparencyPath=Join-Path $dockDir 'transparency.txt'
if($TestUI){$transparencyPath=Join-Path $dir 'transparency.txt'}
$groupTheme=Join-Path (Split-Path $transparencyPath) 'theme.txt'
function Sync-GroupTheme {
    try{
        if(![IO.File]::Exists($groupTheme)){return}
        $stamp=[IO.File]::GetLastWriteTimeUtc($groupTheme).Ticks
        if($S.groupStamp -eq $stamp){return}
        $raw=[IO.File]::ReadAllText($groupTheme)
        if($raw -notmatch '^([0-9a-f]{32}):(.+)$'){return}
        $token=$Matches[1];$name=$Matches[2]
        if(!$themes.Contains($name)){return}
        $ack=Join-Path $dir 'theme-applied'
        if(![IO.File]::Exists($ack) -or [IO.File]::ReadAllText($ack) -ne $token){
            Set-Background $name
            [IO.File]::WriteAllText($ack,$token)
        }
        $S.groupStamp=$stamp
    }catch{if($TestUI){throw}}
}
function Sync-ChipOpacity {
    if(!$S.folded){$mini.Content.Opacity=1.0;$S.alphaStamp=$null;return}
    try{
        $stamp=[IO.File]::GetLastWriteTimeUtc($transparencyPath).Ticks
        if($S.alphaStamp -eq $stamp){return}
        $percent=0
        if([IO.File]::Exists($transparencyPath)){
            $raw=[IO.File]::ReadAllText($transparencyPath)
            if($raw -match '^[0-9]{1,2}$' -and [int]$raw -le 80){$percent=[int]$raw}
        }
        $mini.Content.Opacity=1.0-($percent/100.0)
        $S.alphaStamp=$stamp
    }catch{if($TestUI){throw}}
}
$groupSize=Join-Path (Split-Path $transparencyPath) 'size.txt'
function Sync-GroupSize {
    try{
        if(![IO.File]::Exists($groupSize)){return}
        $stamp=[IO.File]::GetLastWriteTimeUtc($groupSize).Ticks
        if($S.sizeStamp -eq $stamp){return}
        if([IO.File]::ReadAllText($groupSize) -notmatch '^([0-9a-f]{32}):([0-9]{2,3})$'){return}
        $percent=[int]$Matches[2]
        if($percent -lt 70 -or $percent -gt 200){return}
        $S.chipScale=$percent/100.0
        if($S.folded){Set-MiniScale $S.scale -loading}
        $S.sizeStamp=$stamp
    }catch{if($TestUI){throw}}
}
$opacityTimer=New-Object Windows.Threading.DispatcherTimer
$sizeTimer=New-Object Windows.Threading.DispatcherTimer
$sizeTimer.Interval=[timespan]::FromMilliseconds(800)
$sizeTimer.Add_Tick({Sync-GroupSize;Sync-Screens})
$sizeTimer.Start()
$opacityTimer.Interval=[timespan]::FromMilliseconds(180)
$opacityTimer.Add_Tick({Sync-ChipOpacity})
function Set-Folded([bool]$value,[switch]$loading){
    if($value -eq $S.folded){return}
    if(!$loading){
        if($value){
            $S.expandedLeft=$mini.Left
            $S.expandedTop=$mini.Top
            $S.foldRight=$mini.Left+$mini.Width
            $S.foldCenter=$mini.Top+$mini.ActualHeight/2
        }
        Write-State $foldPath @{folded=$value;right=$S.foldRight;center=$S.foldCenter;left=$S.expandedLeft;top=$S.expandedTop}
    }
    $S.folded=$value
    Sync-ChipOpacity
    if($value){$opacityTimer.Start()}else{$opacityTimer.Stop()}
    $S.placed=$true
    if($value){
        $grip.Visibility='Collapsed'
        $usageScroll.Visibility='Collapsed'
        $mini.Content.Padding='0'
        $foldButton.Width=96
        $foldButton.Content=$chip;$foldButton.ToolTip='AI 사용량 펼치기 · 끌어서 이동'
    }else{
        $grip.Visibility='Visible'
        $usageScroll.Visibility='Visible'
        $mini.Content.Padding='0,5'
        $foldButton.Width=20
        $foldButton.Content='▶';$foldButton.ToolTip='클릭하면 접기 · 끌어서 이동'
        $S.foldCenter=$null
        $mini.Left=$S.expandedLeft
        $mini.Top=$S.expandedTop
    }
    [Windows.Automation.AutomationProperties]::SetName($foldButton,$foldButton.ToolTip)
    Set-MiniScale $S.scale -loading
    $mini.UpdateLayout()
    if(!$value){
        $S.foldCenter=$null
        @{x=$mini.Left;y=$mini.Top}|ConvertTo-Json|Set-Content $position -Encoding UTF8
    }
}
function Read-Fold {
    try{
        $saved=Get-Content $foldPath -Raw -Encoding UTF8|ConvertFrom-Json
        if($saved.folded -eq $true -and $null -ne $saved.right -and $null -ne $saved.center){
            Use-Area ([double]$saved.right-48) ([double]$saved.center)
            $S.foldRight=[math]::Max($area.Left+96,[math]::Min($area.Right,[double]$saved.right))
            $S.foldCenter=[math]::Max($area.Top,[math]::Min($area.Bottom,[double]$saved.center))
            $S.expandedLeft=if($null -ne $saved.left){[double]$saved.left}else{$mini.Left}
            $S.expandedTop=if($null -ne $saved.top){[Math]::Max($area.Top,[double]$saved.top)}else{$mini.Top}
            Set-Folded $true -loading
        }
    }catch{if($TestUI){throw}}
}
# 접힌 버튼을 끌면 펼친 창의 기준점도 같은 거리만큼 옮긴다.
function Save-FoldMove {
    $S.foldRight=$mini.Left+$mini.Width
    $S.foldCenter=$mini.Top+$mini.ActualHeight/2
    $S.expandedLeft+=$mini.Left-$S.dragX
    $S.expandedTop=[math]::Max($area.Top,$S.expandedTop+$mini.Top-$S.dragY)
    Write-State $foldPath @{folded=$true;right=$S.foldRight;center=$S.foldCenter;left=$S.expandedLeft;top=$S.expandedTop}
}
function Move-WidgetPointer($screenPoint){
    $dx=($screenPoint.X-$S.dragOrigin.X)*$S.dragScale.M11
    $dy=($screenPoint.Y-$S.dragOrigin.Y)*$S.dragScale.M22
    if(!$S.moved -and [math]::Max([math]::Abs($dx),[math]::Abs($dy)) -lt 4){return}
    $S.moved=$true
    $S.placed=$true
    $x=[math]::Round(($S.dragX+$dx)/$S.dragScale.M11)*$S.dragScale.M11
    $y=[math]::Round(($S.dragY+$dy)/$S.dragScale.M22)*$S.dragScale.M22
    # 마우스가 있는 화면 안에 둔다 — 확장 화면으로 끌고 가면 그 화면으로 넘어간다.
    Use-Area ($screenPoint.X*$S.dragScale.M11) ($screenPoint.Y*$S.dragScale.M22)
    $mini.Left=[math]::Max($area.Left,[math]::Min($area.Right-$mini.ActualWidth,$x))
    $mini.Top=[math]::Max($area.Top,[math]::Min($area.Bottom-$mini.ActualHeight,$y))
}
# 모니터를 꽂거나 빼면 저장해 둔 자리로 다시 놓는다. 그 화면이 없으면 가까운 화면 안에 두고, 저장한 자리는 지우지 않는다.
function Sync-Screens {
    if($S.dragOrigin){return}
    try{
        $now=Get-ScreenLayout
        if($now -eq $S.screens){return}
        $S.screens=$now
        if($S.folded){
            $saved=Get-Content $foldPath -Raw -Encoding UTF8|ConvertFrom-Json
            Use-Area ([double]$saved.right-48) ([double]$saved.center)
            $S.foldRight=[math]::Max($area.Left+$mini.Width,[math]::Min($area.Right,[double]$saved.right))
            $S.foldCenter=[math]::Max($area.Top,[math]::Min($area.Bottom,[double]$saved.center))
            $S.expandedLeft=[double]$saved.left;$S.expandedTop=[double]$saved.top
            $mini.Left=$S.foldRight-$mini.Width
            $mini.Top=[math]::Max($area.Top,[math]::Min($area.Bottom-$mini.ActualHeight,$S.foldCenter-$mini.ActualHeight/2))
        }else{
            $x=$mini.Left;$y=$mini.Top
            if([IO.File]::Exists($position)){$saved=Get-Content $position -Raw -Encoding UTF8|ConvertFrom-Json;$x=[double]$saved.x;$y=[double]$saved.y}
            Use-Area ($x+$mini.Width/2) ($y+20)
            $mini.Left=[math]::Max($area.Left,[math]::Min($area.Right-$mini.ActualWidth,$x))
            $mini.Top=[math]::Max($area.Top,[math]::Min($area.Bottom-$mini.ActualHeight,$y))
        }
    }catch{if($TestUI){throw}}
}
function End-WidgetMove([bool]$released){
    if(!$S.dragOrigin){return}
    $S.dragOrigin=$null
    if($mini.IsMouseCaptured){$mini.ReleaseMouseCapture()}
    if($S.moved){
        if($S.folded){Save-FoldMove}
        else{Write-State $position @{x=$mini.Left;y=$mini.Top}}
    }elseif($released -and $S.foldClick){
        Set-Folded (!$S.folded)
    }
}
$mini.Add_PreviewMouseLeftButtonDown({param($sender,$e)
    if($e.LeftButton -ne 'Pressed'){return}
    # 스크롤 막대는 원래 동작을 유지한다.
    $node=$e.OriginalSource
    while($node -is [Windows.Media.Visual] -and $node -ne $mini){
        if($node -is [Windows.Controls.Primitives.ScrollBar]){return}
        $node=[Windows.Media.VisualTreeHelper]::GetParent($node)
    }
    $S.foldClick=$S.folded -or $foldButton.IsMouseOver
    if(!$mini.CaptureMouse()){return}
    $e.Handled=$true
    $S.dragOrigin=[Windows.Forms.Cursor]::Position
    $S.dragScale=[Windows.PresentationSource]::FromVisual($mini).CompositionTarget.TransformFromDevice
    $S.dragX=$mini.Left;$S.dragY=$mini.Top
    $S.moved=$false
})
$mini.Add_PreviewMouseMove({param($sender,$e)
    if(!$S.dragOrigin){return}
    if($e.LeftButton -ne 'Pressed'){End-WidgetMove $false;return}
    Move-WidgetPointer ([Windows.Forms.Cursor]::Position)
})
$mini.Add_PreviewMouseLeftButtonUp({param($sender,$e)
    if(!$S.dragOrigin){return}
    $e.Handled=$true
    Move-WidgetPointer ([Windows.Forms.Cursor]::Position)
    End-WidgetMove $true
})
$mini.Add_LostMouseCapture({if(!$mini.IsMouseCaptured){End-WidgetMove $false}})
$foldButton.Add_Click({Set-Folded (!$S.folded)})
Read-MiniScale
if(Test-Path $foldPath){Read-Fold}
function Show-ScaleDialog {
    $original=$S.scale
    [xml]$markup=@'
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" Title="AI 사용량 · 위젯 크기" SizeToContent="WidthAndHeight" ResizeMode="NoResize" WindowStartupLocation="CenterScreen" Topmost="True" Background="White" FontFamily="Malgun Gothic" FontSize="13">
<StackPanel Margin="20" Width="310">
<TextBlock Text="펼친 위젯 크기" FontWeight="Bold" FontSize="15"/>
<DockPanel Margin="0,16,0,6">
<TextBlock DockPanel.Dock="Right" Text="%" VerticalAlignment="Center"/>
<TextBox DockPanel.Dock="Right" Name="Percent" Width="52" Margin="12,0,5,0" MaxLength="3" Padding="4" TextAlignment="Center"/>
<Slider Name="Range" Minimum="70" Maximum="200" TickFrequency="1" IsSnapToTickEnabled="True" IsMoveToPointEnabled="True" VerticalAlignment="Center"/>
</DockPanel>
<TextBlock Name="Hint" Text="70~200% · 1% 단위" Foreground="#505866"/>
<DockPanel Margin="0,18,0,0">
<Button Name="Reset" Content="원래 크기" Padding="10,5" DockPanel.Dock="Left"/>
<Button Name="Save" Content="저장" Padding="16,5" DockPanel.Dock="Right" IsDefault="True"/>
<Button Content="취소" Padding="12,5" Margin="0,0,6,0" HorizontalAlignment="Right" IsCancel="True"/>
</DockPanel></StackPanel></Window>
'@
    $dlg=[Windows.Markup.XamlReader]::Load((New-Object Xml.XmlNodeReader $markup))
    $dlg.Owner=$mini
    $slider=$dlg.FindName('Range')
    $box=$dlg.FindName('Percent')
    $save=$dlg.FindName('Save')
    $hint=$dlg.FindName('Hint')
    $slider.Value=[Math]::Round(100*$original)
    $box.Text=[string]$slider.Value
    $slider.Add_ValueChanged({$box.Text=[string][int]$slider.Value})
    $box.Add_TextChanged({
        $valid=$box.Text -match '^(?:[7-9][0-9]|1[0-9]{2}|200)$'
        $save.IsEnabled=$valid
        $hint.Foreground=if($valid){'#505866'}else{'#B91C1C'}
        if($valid){
            $slider.Value=[int]$box.Text
            Set-MiniScale ($slider.Value/100) -loading
        }
    })
    $dlg.FindName('Reset').Add_Click({$box.Text='100'})
    $save.Add_Click({$dlg.DialogResult=$true})
    $dlg.Add_ContentRendered({[void]$box.Focus();$box.SelectAll()})
    if($TestUI){
        $dlg.Add_Loaded({
            $slider.Value=124
            if($box.Text -ne '124' -or $S.scale -ne 1.24){throw 'slider'}
            $box.Text='201'
            if($save.IsEnabled){throw 'invalid'}
            $box.Text='117'
            if($slider.Value -ne 117){throw 'input'}
            $dlg.DialogResult=$true
        })
    }
    if($dlg.ShowDialog()){Set-MiniScale ($slider.Value/100)}
    else{Set-MiniScale $original -loading}
}
$scaleMenu.Add_Click({Show-ScaleDialog})
$mini.Add_PreviewMouseWheel({param($sender,$event)
    if([Windows.Input.Keyboard]::Modifiers -eq 'Control'){
        $event.Handled=$true
        if($event.Delta -gt 0){Set-MiniScale ($S.scale+0.1)}else{Set-MiniScale ($S.scale-0.1)}
    }
})
function Ensure-VisibleAccount {
    if($A.Count -and !@($A|Where-Object {!$_.hidden}).Count){
        $A[0]|Add-Member -NotePropertyName hidden -NotePropertyValue $false -Force
    }
}
function Sync-AccountMenu {
    $shown=@($A|Where-Object {!$_.hidden}).Count
    foreach($opt in $accountMenu.Items){
        if($opt.Uid -eq 'opus'){
            $opt.IsChecked=!$opt.Tag.extraOff
            $opt.IsEnabled=!$opt.Tag.hidden
            continue
        }
        $opt.IsChecked=!$opt.Tag.hidden
        $opt.IsEnabled=$opt.Tag.hidden -eq $true -or $shown -gt 1
    }
}
function Build-AccountMenu {
    Ensure-VisibleAccount
    $accountMenu.Items.Clear()
    foreach($acct in $A){
        $opt=New-Object Windows.Controls.MenuItem
        $opt.Header=(Get-Label $acct).Replace('_','__')
        $opt.Tag=$acct
        $opt.IsCheckable=$true
        $opt.StaysOpenOnClick=$true
        $opt.Add_Click({param($sender,$event)
            $record=$sender.Tag
            if(!$record.hidden -and @($A|Where-Object {!$_.hidden}).Count -le 1){Sync-AccountMenu;return}
            $record|Add-Member -NotePropertyName hidden -NotePropertyValue (!$record.hidden) -Force
            Save-List
            $key=$record.id
            if($record.hidden){
                if($S.jobs[$key]){Remove-Job $S.jobs[$key] -Force;$S.jobs.Remove($key)}
                if($S.pick -eq $key){$S.pick='off';Write-State $pickPath @{choice='off'}}
                if($S.data[$key].Rows -and $S.data[$key].Fail -notlike '조회 제한*'){$S.data[$key]|Add-Member -NotePropertyName Fail -NotePropertyValue '조회 중지' -Force}
            }elseif($S.data[$key].Fail -notlike '조회 제한*'){$S.next.Remove($key)}
            Save-State
            Sync-AccountMenu
            Build-PickMenu
            Draw-Mini
        })
        [void]$accountMenu.Items.Add($opt)
        # 안티그래비티의 Opus 칸은 계정과 따로 끄고 켠다
        if(!$S.data[$acct.id].Extra -and !$acct.extraOff){continue}
        $sub=New-Object Windows.Controls.MenuItem
        $sub.Header='   └ Opus';$sub.Uid='opus';$sub.Tag=$acct
        $sub.IsCheckable=$true;$sub.StaysOpenOnClick=$true
        $sub.Add_Click({param($sender,$event)
            $sender.Tag|Add-Member -NotePropertyName extraOff -NotePropertyValue (!$sender.Tag.extraOff) -Force
            Save-List
            Sync-AccountMenu
            Draw-Mini
        })
        [void]$accountMenu.Items.Add($sub)
    }
    Sync-AccountMenu
}
$mini.ContextMenu.Add_Opened({Build-AccountMenu;Build-PickMenu})
$mini.Add_Closed({$S.quit=$true;if(!$TestUI){[Windows.Threading.Dispatcher]::CurrentDispatcher.InvokeShutdown()}})
$w.Add_Closing({param($sender,$event)
    if($S.quit){return}
    if($A.Count){$event.Cancel=$true;Invoke-Choice widget}
    else {$S.quit=$true;$mini.Close()}
})
function Mini-Text($parent,$text,$width,$color=$S.ink){
    $t=New-Object Windows.Controls.TextBlock
    $t.Text=$text;$t.Width=$width;$t.FontSize=11;$t.FontWeight="Medium";$t.Foreground=$color
    $t.VerticalAlignment='Center';$t.TextTrimming='CharacterEllipsis'
    Put $parent $t
}
# 설치 폴더의 아이콘을 한 번만 읽고 원본 파일 잠금을 해제한다.
$serviceIcons=@{}
$iconFiles=@{Claude='claude.png';GPT='codex.png';Anti='ag.png'}
foreach($key in $iconFiles.Keys){
    $path=Join-Path $PSScriptRoot ('icons\'+$iconFiles[$key])
    try {
        $image=New-Object Windows.Media.Imaging.BitmapImage
        $image.BeginInit()
        $image.CacheOption='OnLoad'
        $image.UriSource=[uri]$path
        $image.EndInit()
        $image.Freeze()
        $serviceIcons[$key]=$image
    } catch {
        if($TestUI){throw}
    }
}
function Format-MiniReset([datetimeoffset]$dt,[datetimeoffset]$now){
    if($dt -le $now){return '초기화'}
    if($dt.Date -le $now.Date.AddDays(1)){return $dt.ToString('HH\:mm')}
    return $dt.ToString('MM\/dd')
}
function Add-Bands($detail,$rows,$old,$tipRow){
    foreach($line in $rows){
        $band=New-Object Windows.Controls.StackPanel
        $band.Orientation='Horizontal';$band.Height=19;Put $detail $band
        $pct=[Math]::Min(100.0,[Math]::Max(0.0,[double]$line.Pct))
        $fg=if($old){$S.dim}else{$S.ink}
        Mini-Text $band $line.Name 34 $fg
        $track=New-Object Windows.Controls.Border
        $track.Width=53;$track.Height=7;$track.Background=$S.track;$track.Margin='0,0,5,0'
        $bar=New-Object Windows.Controls.Border
        $bar.Width=53*$pct/100;$bar.HorizontalAlignment='Left'
        $bar.Background=if($old){$S.dim}elseif($pct -ge 90){$S.bad}elseif($pct -ge 70){$S.warning}else{$S.good}
        $track.Child=$bar;Put $band $track
        Mini-Text $band ('{0:N0}%' -f $pct) 35 $fg
        $reset=''
        if($line.Reset){
            $dt=([DateTimeOffset]$line.Reset).ToOffset($now.Offset)
            $reset=Format-MiniReset $dt $now
            $tipRow.ToolTip+=[Environment]::NewLine+"$($line.Name) 초기화  "+$dt.ToString('yyyy-MM-dd HH:mm')
        }elseif($pct -eq 0){
            # 한 번 써야 초기화 시각이 정해진다
            $reset='미사용'
            $tipRow.ToolTip+=[Environment]::NewLine+"$($line.Name) 초기화  쓰기 시작하면 정해집니다"
        }
        Mini-Text $band $reset 38 $S.hint
    }
}
# 끊긴 작업 이어서 하기. 파일이 아직 없으면(업데이트 도중) 이 기능만 쉰다
$resumeFile=Join-Path $PSScriptRoot 'resume.ps1'
if(!(Get-Command Start-ResumeWidget -ErrorAction SilentlyContinue) -and (Test-Path -LiteralPath $resumeFile)){. $resumeFile;$S.resume=$true}
function Draw-Mini {
    $stack.Children.Clear()
    $now=[DateTimeOffset]::UtcNow.ToOffset([TimeSpan]::FromHours(9))
    foreach($entry in $A){
        if($entry.hidden){continue}
        $id=$entry.id;$data=$S.data[$id]
        $row=New-Object Windows.Controls.StackPanel
        $row.Orientation='Horizontal';$row.Margin='0,3,0,3'
        $row.ToolTip="$($names[$entry.service])  $($entry.alias)  $($data.Plan)  $($data.Checked)  $($data.Fail)`n우클릭으로 계정 관리 · 드래그로 이동"
        Put $stack $row
        $badge=New-Object Windows.Controls.StackPanel
        $badge.VerticalAlignment='Center';Put $row $badge
        $badge.Width=47
        $badge.Margin='0,0,2,0'
        if($serviceIcons[$entry.service]){
            $icon=New-Object Windows.Controls.Image
            $icon.Width=18;$icon.Height=18
            $icon.Source=$serviceIcons[$entry.service]
            [Windows.Media.RenderOptions]::SetBitmapScalingMode($icon,'HighQuality')
            [Windows.Automation.AutomationProperties]::SetName($icon,$names[$entry.service])
            if($S.light -and $entry.service -eq 'GPT'){
                $plate=New-Object Windows.Controls.Border
                $plate.Background='#30323A';$plate.CornerRadius='5';$plate.Padding='1'
                $plate.HorizontalAlignment='Center';$plate.Child=$icon
                Put $badge $plate
            }else{Put $badge $icon}
        }else{
            Mini-Text $badge $names[$entry.service] 47
        }
        # 별칭을 비워 두면 아이콘만 보인다
        if($entry.alias -and $entry.alias -ne $names[$entry.service]){Mini-Text $badge $entry.alias 47}
        elseif($entry.alias -and $data.Plan){Mini-Text $badge $data.Plan 47}
        foreach($child in $badge.Children){
            if($child -is [Windows.Controls.TextBlock]){$child.TextAlignment='Center'}
        }
        $detail=New-Object Windows.Controls.StackPanel
        $detail.VerticalAlignment='Center';Put $row $detail
        if(!$data.Rows){
            $reason=if($S.login[$id]){'로그인 중…'}elseif($data.Fail){$data.Fail}else{'조회 중…'}
            Mini-Text $detail $reason 159 $S.hint
            continue
        }
        Add-Bands $detail $data.Rows $data.Fail $row
        if($data.Fail){Mini-Text $detail "이전 기록  $($data.Checked)" 162 $S.warning}
        # 안티그래비티의 Claude 한도는 Gemini 와 따로 세므로 바로 아래 칸에 둔다
        if($data.Extra -and !$entry.extraOff){
            $more=New-Object Windows.Controls.StackPanel
            $more.Orientation='Horizontal';$more.Margin='0,0,0,3'
            $more.ToolTip="$(Get-Label $entry)의 Claude 모델(Opus · Sonnet) 한도  $($data.Checked)"
            Put $stack $more
            $side=New-Object Windows.Controls.StackPanel
            $side.Width=47;$side.Margin='0,0,2,0';$side.VerticalAlignment='Center';Put $more $side
            Mini-Text $side 'Opus' 47
            $side.Children[0].TextAlignment='Center'
            $lines=New-Object Windows.Controls.StackPanel
            $lines.VerticalAlignment='Center';Put $more $lines
            Add-Bands $lines $data.Extra $data.Fail $more
        }
    }
    if($S.pick -ne 'off'){
        $winner=Get-Recommendation
        $label=if($winner){Get-Label $winner}else{'추천 가능한 계정 없음'}
        Mini-Text $stack "맡길 AI  ▶  $label" 211 $S.accent
    }
    if($S.resume -and $R.ready){try{Add-ResumeLine}catch{Write-ResumeLog "줄 $($_.Exception.Message)"}}
}
function Refresh-Window {
    if($S.mode -eq 'widget'){
        Ensure-VisibleAccount
        Draw-Mini
        if($w.IsVisible){$w.Hide()}
        if(!$mini.IsVisible){$mini.Show()}
        return
    }
    if($mini.IsVisible){$mini.Hide()}
    $root.Children.Clear()
    Caption $root 'AI   /   사용량' 12 $blue $true
    if($S.mode -eq 'add'){
        $k=$S.service
        $editing=[bool]$S.editing
        $same=@($A|Where-Object service -eq $k)
        $label=if($editing){'별칭 변경'}else{'계정 연결'}
        Caption $root "$($names[$k])  $label" 23 $ink $true
        $p=Card
        $hint=if($same.Count){'다른 계정과 구분할 별칭을 입력하세요.'}else{'별칭은 비워 둬도 되고, 나중에 바꿀 수 있어요.'}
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
    if($A.Count){Btn (Row $root) '설정 완료 · 작은 위젯 보기' widget '' $blue White}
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
    if(!$A.Count){Caption $root '계정을 하나 연결하면 위젯을 시작할 수 있습니다.' 12 $muted}
    if(!$w.IsVisible){$w.Show();[void]$w.Activate()}
}
function Show-Entry($entry,$p){
    $id=$entry.id;$k=$entry.service;$data=$S.data[$id]
    $plan=if($data.Plan){" · $($data.Plan)"}else{''}
    $display=if($entry.alias){$entry.alias}else{$names[$k]}
    if($display -eq $data.Plan){$plan=''}
    Caption $p "$display$plan"  15 $colors[$k] $true
    if($S.login[$id]){Caption $p '브라우저에서 로그인해 주세요.'}
    elseif($entry.hidden){Caption $p '숨김 · 조회 중지' 12 $muted}
    elseif($data.Rows){
        if($data.Fail){Caption $p "$($data.Fail) · 이전 기록" 12 '#9F440A'}
        Caption $p ("{0} 조회" -f $data.Checked) 11 $muted
        foreach($line in @($data.Rows)+@($data.Extra|Where-Object {$_})){
            $title=if(@($data.Extra) -contains $line){"Opus · Sonnet  $($line.Name)"}else{$line.Name}
            $pct=[math]::Max(0,[math]::Min(100,[double]$line.Pct))
            $rt=if($pct -eq 0){'미사용'}else{''}
            if($line.Reset){
                $kst=[timespan]::FromHours(9);$dt=([datetimeoffset]$line.Reset).ToOffset($kst);$now=[datetimeoffset]::UtcNow.ToOffset($kst)
                $rt=if($dt -le $now){'초기화됨'}else{$dt.ToString('MM\/dd HH:mm')}
            }
            Caption $p ("{0}     {1:N0}% 사용       {2}" -f $title,$pct,$rt) 12
            $bar=New-Object Windows.Controls.ProgressBar;$bar.Height=6;$bar.Value=$pct;$bar.Foreground=$colors[$k];$bar.Margin='0,0,0,6';Put $p $bar
        }
    }else{Caption $p $(if($data.Fail){$data.Fail}else{'조회 중…'}) 12 $muted}
    if($S.mode -eq 'setup'){
        $r=Row $p
        Btn $r '별칭 변경' edit $id
        if(!$S.login[$id]){Btn $r '다시 로그인' login $id
            if(!$S.links -or !$S.links.$id){Btn $r '목록에서 빼기' remove $id '#FAEBEE' '#AE3048'}
        }
    }
}
function Invoke-Choice($cmd,$value){
    $entry=$A|Where-Object id -eq $value
    switch($cmd){
        add {$S.service=$value;$S.editing='';$S.mode='add'}
        edit {$S.editing=$value;$S.service=$entry.service;$S.mode='add'}
        save {
            $alias=$S.box.Text.Trim()
            # 같은 서비스 안에서만 겹치지 않으면 된다. 빈 별칭도 하나는 둘 수 있다
            if(@($A|Where-Object {$_.service -eq $S.service -and $_.id -ne $S.editing -and [string]$_.alias -eq $alias}).Count){
                [void][Windows.MessageBox]::Show($w,"같은 $($names[$S.service]) 계정과 겹치지 않는 별칭을 입력하세요.");return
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
            $S.data.Remove($value);Save-State
            if(!$TestUI){
                $S.login[$value]=Start-Process "$PSHOME\powershell.exe" -ArgumentList ('-NoProfile -ExecutionPolicy Bypass -File "'+$provider+'" '+$entry.service+' '+$entry.id+' -login') -PassThru
            }
        }
        remove {
            if(!$entry -or ($S.links -and $S.links.$value)){return}
            $answer='No'
            if(!$TestUI){
                $answer=[Windows.MessageBox]::Show($w,"$(Get-Label $entry) 계정을 목록에서 뺄 때 위젯 전용 로그인 파일도 삭제할까요?"+[Environment]::NewLine+'예 = 파일도 삭제 / 아니요 = 파일 유지 / 취소 = 변경 없음','계정 관리','YesNoCancel','Question','Cancel')
                if($answer -eq 'Cancel'){return}
            }
            if($S.jobs[$value]){Remove-Job $S.jobs[$value] -Force;$S.jobs.Remove($value)}
            if($answer -eq 'Yes'){
                try{Remove-WidgetLogin $entry}catch{[void][Windows.MessageBox]::Show('파일 삭제 실패 · 계정을 유지합니다.');return}
            }
            $A.Remove($entry);Ensure-VisibleAccount;Save-List
            $S.data.Remove($value)
            if($S.pick -eq $value){$S.pick='off';Write-State $pickPath @{choice='off'}}
            Save-State
        }
        setup {$S.mode='setup'}
        widget {$S.mode='widget'}
        refresh {foreach($rec in $A){if($S.data[$rec.id].Fail -notlike '조회 제한*'){$S.next.Remove($rec.id)}}}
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
        if($entry.hidden){continue}
        $job=$S.jobs[$id]
        if($job){
            if($job.State -in 'Running','NotStarted' -and $job.PSBeginTime -gt (Get-Date).AddSeconds(-75)){continue}
            $timedOut=$job.State -in 'Running','NotStarted'
            try {$data=Receive-Job $job -ErrorAction Stop|ConvertFrom-Json -ErrorAction Stop}catch{$data=$null}
            Remove-Job $job -Force;$S.jobs.Remove($id)
            if($timedOut){$data=@{Fail='시간 초과'}}elseif(!$data){$data=@{Fail='조회 실패'}}
            if($data.Rows){
                $data|Add-Member Checked (Get-Date -Format 'MM/dd HH:mm')
            } elseif($S.data[$id].Rows){
                $data=@{Fail=$data.Fail;Rows=$S.data[$id].Rows;Extra=$S.data[$id].Extra;Plan=$S.data[$id].Plan;Checked=$S.data[$id].Checked}
            }
            $S.data[$id]=$data
            $S.next[$id]=(Get-Date).AddSeconds((Get-Delay $entry $data.Fail))
            $changed=$true
        }
        if($S.next[$id] -gt (Get-Date) -or $S.jobs.Count -ge 3){continue}
        $S.jobs[$id]=Start-Job -ScriptBlock {param($path,$k,$key) & $path $k $key} -ArgumentList $provider,$entry.service,$id
    }
    if($changed){Save-State}
    if($changed -and $S.mode -ne 'add'){Refresh-Window}
}
function Start-Display {
    $S.mode=if($A.Count){'widget'}else{'setup'}
    Refresh-Window
}
if ($TestUI){
    Start-Display
    if(!$w.IsVisible -or $mini.IsVisible){throw 'initial setup'}
    foreach($k in 'Claude','GPT','Anti'){
        foreach($n in 1,2){Invoke-Choice add $k;$S.box.Text="$k$n";Invoke-Choice save}
    }
    if($A.Count -ne 6 -or @($A.id|Select-Object -Unique).Count -ne 6){throw 'IDs'}
    $first=$A[0].id;Invoke-Choice edit $first;$S.box.Text='개인';Invoke-Choice save
    if($A[0].id -ne $first -or $A[0].alias -ne '개인'){throw 'rename'}
    foreach($blank in $A[0],$A[2]){Invoke-Choice edit $blank.id;$S.box.Text='';Invoke-Choice save}
    if($A[0].alias -ne '' -or $A[2].alias -ne '' -or (Get-Label $A[0]) -ne $names[$A[0].service]){throw 'blank alias'}
    Invoke-Choice edit $first;$S.box.Text='개인';Invoke-Choice save
    $tomorrow=[datetimeoffset]::UtcNow.ToOffset([timespan]::FromHours(9))
    $tomorrow=$tomorrow.AddDays(1).AddHours(-$tomorrow.Hour).AddMinutes(7-$tomorrow.Minute)
    foreach($sample in $A){
        $S.data[$sample.id]=@{Rows=@(@{Name='5시간';Pct=30;Reset=$tomorrow},@{Name='7일';Pct=95;Reset=$tomorrow.AddDays(3).AddHours(18)})}
    }
    Invoke-Choice widget
    $mini.UpdateLayout()
    for($i=0;$i -lt $A.Count;$i++){
        $icon=$stack.Children[$i].Children[0].Children[0]
        if($icon -isnot [Windows.Controls.Image] -or $icon.Source.PixelWidth -lt 18 -or $icon.Source.UriSource.LocalPath -ne (Join-Path $PSScriptRoot ('icons\'+$iconFiles[$A[$i].service]))){throw 'service icon'}
    }
    $sampleRow=$stack.Children[0]
    $bands=$sampleRow.Children[1].Children
    if($bands[0].Children[3].Text -ne '00:07' -or $bands[1].Children[3].Text -ne $tomorrow.AddDays(3).ToString('MM\/dd')){throw 'compact reset'}
    $midnight=[datetimeoffset]'2027-01-01T00:00:00+09:00'
    $weekly=$midnight.AddDays(1).AddHours(20).AddMinutes(56)
    if((Format-MiniReset $weekly $midnight.AddSeconds(-1)) -ne '01/02'){throw 'day after tomorrow'}
    if((Format-MiniReset $weekly $midnight) -ne '20:56'){throw 'tomorrow'}
    if((Format-MiniReset $weekly $midnight.AddDays(1)) -ne '20:56'){throw 'today'}
    if((Format-MiniReset $weekly $weekly) -ne '초기화'){throw 'elapsed'}
    foreach($line in $S.data[$first].Rows){
        if(!$sampleRow.ToolTip.Contains($line.Reset.ToString('yyyy-MM-dd HH:mm'))){throw 'reset tooltip'}
    }
    $shot=New-Object Windows.Media.Imaging.RenderTargetBitmap ([int]$mini.ActualWidth),([int]$mini.ActualHeight),96,96,([Windows.Media.PixelFormats]::Pbgra32)
    $shot.Render($mini)
    $png=New-Object Windows.Media.Imaging.PngBitmapEncoder
    $png.Frames.Add([Windows.Media.Imaging.BitmapFrame]::Create($shot))
    $output=[IO.File]::Create((Join-Path $env:TEMP 'school-ai-mini-icons.png'))
    try{$png.Save($output)}finally{$output.Dispose()}
    if(!$mini.IsVisible -or $w.IsVisible -or $stack.Children.Count -ne 6){throw 'compact'}
    function Test-Click($item){$item.RaiseEvent((New-Object Windows.RoutedEventArgs ([Windows.Controls.MenuItem]::ClickEvent)))}
    # 안티그래비티 Claude 한도: 바로 아래 칸 하나, 저장·복원, 추천은 Gemini 만 본다
    $ag=$A[4].id
    $S.data[$ag].Extra=@(@{Name='5시간';Pct=12;Reset=$tomorrow},@{Name='7일';Pct=0;Reset=$null})
    Draw-Mini;$mini.UpdateLayout()
    $more=$stack.Children[5]
    if($stack.Children.Count -ne 7 -or $more.Children[0].Children[0].Text -ne 'Opus' -or $more.Children[1].Children.Count -ne 2 -or $more.Children[1].Children[0].Children[2].Text -ne '12%'){throw 'opus band'}
    if($more.Children[1].Children[0].Children[3].Text -ne '00:07' -or $more.Children[1].Children[1].Children[3].Text -ne '미사용' -or !$more.ToolTip.Contains($tomorrow.ToString('yyyy-MM-dd HH:mm'))){throw 'opus reset'}
    $shot=New-Object Windows.Media.Imaging.RenderTargetBitmap ([int]$mini.ActualWidth),([int]$mini.ActualHeight),96,96,([Windows.Media.PixelFormats]::Pbgra32)
    $shot.Render($mini)
    $png=New-Object Windows.Media.Imaging.PngBitmapEncoder
    $png.Frames.Add([Windows.Media.Imaging.BitmapFrame]::Create($shot))
    $output=[IO.File]::Create((Join-Path $env:TEMP 'school-ai-mini-opus.png'))
    try{$png.Save($output)}finally{$output.Dispose()}
    Save-State
    $keep=$S.data;$S.data=@{};Read-State
    if(@($S.data[$ag].Extra).Count -ne 2 -or $S.data[$ag].Extra[0].Pct -ne 12 -or $S.data[$A[0].id].Extra){throw 'opus saved'}
    $S.data=$keep
    Build-AccountMenu
    $opus=$accountMenu.Items[5]
    if($accountMenu.Items.Count -ne 7 -or $opus.Uid -ne 'opus' -or !$opus.IsChecked){throw 'opus menu'}
    Test-Click $opus
    if($stack.Children.Count -ne 6 -or $opus.IsChecked -or $A[4].hidden){throw 'opus off'}
    $A.Clear();Read-List;Build-AccountMenu;Draw-Mini
    $opus=$accountMenu.Items[5]
    if($stack.Children.Count -ne 6 -or $opus.IsChecked){throw 'opus off saved'}
    Test-Click $opus
    if($stack.Children.Count -ne 7 -or !$opus.IsChecked){throw 'opus on'}
    Test-Click $accountMenu.Items[4]
    if($stack.Children.Count -ne 5 -or $opus.IsEnabled){throw 'opus follows account'}
    Test-Click $accountMenu.Items[4]
    if($S.data[$ag].Fail){$S.data[$ag].Remove('Fail')}
    $S.next.Remove($ag)
    $S.data[$ag].Remove('Extra')
    Draw-Mini;$mini.UpdateLayout()
    if(!$grip.IsVisible){throw 'grip'}
    $S.dragOrigin=New-Object Windows.Point 200,200
    $S.dragScale=[Windows.PresentationSource]::FromVisual($mini).CompositionTarget.TransformFromDevice
    $S.dragX=$mini.Left;$S.dragY=$mini.Top;$S.moved=$false
    Move-WidgetPointer (New-Object Windows.Point 202,201)
    if($S.moved){throw 'click tolerance'}
    Move-WidgetPointer (New-Object Windows.Point 170,170)
    $draggedLeft=$mini.Left
    Move-WidgetPointer (New-Object Windows.Point 170,170)
    if(!$S.moved -or [math]::Abs($mini.Left-$draggedLeft) -gt 0.1){throw "drag drift $draggedLeft $($mini.Left) $($S.moved)"}
    $mini.Left=$S.dragX;$mini.Top=$S.dragY
    $S.dragOrigin=$null;$S.moved=$false
    $homeLeft=$mini.Left;$homeTop=$mini.Top
    foreach($fold in $false,$true){
        Set-Folded $fold
        foreach($screen in @([Windows.Forms.Screen]::AllScreens|Sort-Object Primary)){
            $q=$screen.WorkingArea;$m=$S.dragScale.M11
            $S.dragX=$mini.Left;$S.dragY=$mini.Top;$S.moved=$false
            $S.dragOrigin=New-Object Windows.Point (($mini.Left+20)/$m),(($mini.Top+10)/$m)
            Move-WidgetPointer (New-Object Windows.Point ($q.Left+$q.Width/2),($q.Top+$q.Height/2))
            End-WidgetMove $true
            $mini.UpdateLayout()
            $at=$mini.Left;$down=$mini.Top
            if($at -lt $q.Left*$m-1 -or $at+$mini.ActualWidth -gt $q.Right*$m+1 -or [math]::Abs($at+20-($q.Left+$q.Width/2)*$m) -gt 2){throw "screen drag $($screen.DeviceName) $at"}
            $mini.Left=5000;$S.screens='changed';Sync-Screens
            if([math]::Abs($mini.Left-$at) -gt 1 -or [math]::Abs($mini.Top-$down) -gt 1){throw "screen restore $($screen.DeviceName) $at $($mini.Left) / $down $($mini.Top)"}
            if($fold){
                Set-Folded $false;$mini.UpdateLayout()
                if($mini.Left -lt $q.Left*$m-1 -or $mini.Left+$mini.ActualWidth -gt $q.Right*$m+1){throw "screen unfold $($screen.DeviceName)"}
                Set-Folded $true;$mini.UpdateLayout()
            }
            Write-Host "화면 이동 통과 접힘=$fold $($screen.DeviceName) left=$([int]$at)"
        }
    }
    Set-Folded $false
    Use-Area ($homeLeft+20) ($homeTop+20)
    $mini.Left=$homeLeft;$mini.Top=$homeTop;$mini.UpdateLayout()
    $edge=$mini.Left+$mini.Width
    $initialHeight=$mini.ActualHeight
    $initialTop=$mini.Top
    function Test-FoldClick {
        $foldButton.RaiseEvent((New-Object Windows.RoutedEventArgs ([Windows.Controls.Button]::ClickEvent)))
        $mini.UpdateLayout()
    }
    Test-FoldClick
    if($grip.IsVisible -or !$S.folded -or $usageScroll.IsVisible -or [math]::Abs($mini.Width-96) -gt 1 -or [math]::Abs($mini.ActualHeight-28) -gt 1){throw "fold $($mini.ActualHeight)"}
    Draw-Mini
    if($stack.Children.Count -ne 6 -or [math]::Abs($mini.Left+$mini.Width-$edge) -gt 1){throw 'folded refresh'}
    [IO.File]::WriteAllText($transparencyPath,'65')
    Sync-ChipOpacity
    if([Math]::Abs($mini.Content.Opacity-0.35) -gt 0.001){throw "folded transparency"}
    if($colorGrid.Children.Count -ne 12){throw "palette"}
    foreach($option in $colorGrid.Children){
        $option.RaiseEvent((New-Object Windows.RoutedEventArgs ([Windows.Controls.Button]::ClickEvent)))
        if($option.Content.Visibility -ne "Visible" -or $mini.Content.Background.Color.ToString() -ne ('#FF'+$themes[$option.Tag].Substring(1))){throw 'background'}
    }
    if((Get-Content $themePath -Raw -Encoding UTF8|ConvertFrom-Json).name -ne '핑크'){throw 'saved color'}
    if(!$S.light -or $chip.Children[1].Foreground.Color.R -gt 80 -or $stack.Children[0].Children[1].Children[0].Children[0].Foreground.Color.R -gt 80){throw 'pink contrast'}
    Set-Background '검정'
    if($S.light -or $chip.Children[1].Foreground.Color.R -lt 200){throw 'dark contrast'}
    [IO.File]::WriteAllText($groupTheme,([guid]::NewGuid().ToString('N')+':핑크'))
    Sync-GroupTheme
    if($S.selectedColor -ne '핑크'){throw 'dock theme'}
    Set-Background '검정'
    $S.groupStamp=$null
    Sync-GroupTheme
    if($S.selectedColor -ne '검정'){throw 'individual override'}
    $realProvider=$provider
    $provider=Join-Path $dir 'fake-provider.ps1'
    Set-Content $provider -Value '''{"Rows":[{"Name":"5시간","Pct":42,"Reset":null}]}''' -Encoding UTF8
    $beforeFoldData=$S.data
    $S.data=@{}
    $deadline=(Get-Date).AddSeconds(30)
    do{
        Check-Accounts
        Start-Sleep -Milliseconds 150
    }until($S.data.Count -eq 6 -or (Get-Date) -gt $deadline)
    if($S.data.Count -ne 6 -or $S.jobs.Count -or !$S.folded){throw 'folded jobs'}
    foreach($rec in $A){if($S.data[$rec.id].Rows[0].Pct -ne 42){throw 'folded quota'}}
    $S.data=$beforeFoldData
    $S.next.Clear()
    $provider=$realProvider
    Draw-Mini
    $S.folded=$false
    Read-Fold
    if(!$S.folded -or $foldButton.Content -ne $chip){throw 'restore fold'}
    Test-FoldClick
    if(!$usageScroll.IsVisible -or $mini.Width -ne 244 -or $mini.ActualHeight -ne $initialHeight){throw 'unfold'}
    if([math]::Abs($mini.Top-$initialTop) -gt 2){throw "fold position $initialTop $($mini.Top)"}
    Test-FoldClick
    $stack.Children.RemoveAt(0)
    Test-FoldClick
    if([math]::Abs($mini.Top-$initialTop) -gt 1){throw 'fold after content resize'}
    Draw-Mini
    $mini.UpdateLayout()
    Test-FoldClick
    Set-MiniScale 1.2
    Test-FoldClick
    if($mini.Content.Opacity -ne 1.0){throw "expanded transparency"}
    if([Math]::Abs($mini.Width-293) -gt 1 -or $S.folded){throw "folded scale $($mini.Width) $($S.folded) $($S.scale)"}
    Set-MiniScale 1
    $mini.ContextMenu.PlacementTarget=$mini
    $mini.ContextMenu.IsOpen=$true
    $mini.UpdateLayout()
    if($accountMenu.Items.Count -ne 6){throw 'menu open'}
    if($updateMenu.Header -ne '업데이트 확인' -or $mini.ContextMenu.Items[9].Header -ne '끄기'){throw 'update menu'}
    Test-Click $updateMenu
    if($S.updater){throw 'test isolation'}
    $mini.ContextMenu.IsOpen=$false
    $pickMenu=$mini.ContextMenu.Items[4]
    if($S.pick -ne 'off' -or $pickMenu.Items.Count -ne 6){throw 'default pick'}
    Test-Click $pickMenu.Items[1]
    if(!(Get-Recommendation) -or $stack.Children.Count -ne 7){throw 'auto pick'}
    Test-Click $pickMenu.Items[3]
    if((Get-Recommendation).id -ne $A[3].id){throw 'manual pick'}
    $before=$S.data;$S.data=@{}
    Read-State
    if($S.data.Count -ne 6 -or (Get-Recommendation) -or !$S.data[$first].Fail){throw 'cache restore'}
    $S.data=$before
    Test-Click $pickMenu.Items[0]
    foreach($delay in 15,30,120){if((Get-Delay $A[0] '통신 실패') -ne $delay){throw 'retry'}}
    if((Get-Delay $A[0] '조회 제한') -ne 300){throw 'throttle'}
    foreach($rec in $A[0,2,4]){
        $path=Join-Path $dir $rec.id
        $leaf=@{Claude='.credentials.json';GPT='auth.json';Anti='.gemini\antigravity-cli\antigravity-oauth-token'}[$rec.service]
        $target=Join-Path $path $leaf
        [void][IO.Directory]::CreateDirectory((Split-Path $target))
        Set-Content $target 'fixture'
        Set-Content "$path\keep.txt" 'fixture'
        Remove-WidgetLogin $rec
        if((Test-Path $target) -or !(Test-Path "$path\keep.txt")){throw 'login removal'}
    }
    foreach($i in 0..4){Test-Click $accountMenu.Items[$i]}
    $S.next[$A[5].id]=(Get-Date).AddMinutes(1)
    Check-Accounts
    if($S.jobs.Count){throw 'hidden requests'}
    if($stack.Children.Count -ne 1 -or $accountMenu.Items[5].IsEnabled){throw 'last visible'}
    Test-Click $accountMenu.Items[5]
    if($stack.Children.Count -ne 1){throw 'last hidden'}
    Test-Click $scaleMenu
    $mini.UpdateLayout()
    if($mini.ActualWidth -le 244 -or $S.scale -ne 1.17){throw 'larger'}
    $A.Clear();Read-List;Read-MiniScale;Build-AccountMenu
    if($S.scale -ne 1.17 -or $accountMenu.Items[0].IsChecked -or !$accountMenu.Items[5].IsChecked){throw 'preferences'}
    foreach($i in 0..4){Test-Click $accountMenu.Items[$i]}
    if($stack.Children.Count -ne 6){throw 'restore visible'}
    Set-MiniScale 3
    $mini.UpdateLayout()
    if($mini.ActualWidth -ne 488 -or $mini.ActualHeight -gt $area.Height){throw 'scaled bounds'}
    if($S.scale -ne 2){throw 'max'}
    Set-MiniScale 1.9
    if($S.scale -ne 1.9){throw 'smaller'}
    Set-MiniScale 0.4
    if($S.scale -ne 0.7){throw 'min'}
    Set-MiniScale 1
    if($mini.Width -ne 244 -or $S.scale -ne 1){throw 'reset'}
    $mini.ContextMenu.Items[1].RaiseEvent((New-Object Windows.RoutedEventArgs ([Windows.Controls.MenuItem]::ClickEvent)))
    if(!$w.IsVisible -or $mini.IsVisible){throw 'manage'}
    $w.Close()
    if(!$mini.IsVisible -or $w.IsVisible){throw 'close'}
    Invoke-Choice setup
    Invoke-Choice remove $first
    if((Get-Content $file -Raw -Encoding UTF8|ConvertFrom-Json).accounts.Count -ne 5){throw 'delete'}
    $A.Clear();Read-List
    if ($A.Count -ne 5){throw 'reload'}
    Start-Display
    if($w.IsVisible -or !$mini.IsVisible -or $stack.Children.Count -ne 5){throw 'saved accounts'}
    $mini.ContextMenu.Items[0].RaiseEvent((New-Object Windows.RoutedEventArgs ([Windows.Controls.MenuItem]::ClickEvent)))
    if($w.IsVisible -or !$mini.IsVisible){throw 'refresh'}
    foreach($rec in $A){$rec|Add-Member -NotePropertyName hidden -NotePropertyValue $true -Force}
    $A[0].hidden=$false
    if(!$S.resume){throw 'resume file'}
    Install-Resume
    $soon=[DateTimeOffset]::UtcNow.ToUnixTimeSeconds()+5400;$past=$soon-9000
    $R.view=[pscustomobject]@{tasks=@(
        [pscustomobject]@{id='a';tool='app';auto=$false;status='found';title='학급 안내문 초안 다듬기';ended=$past;due=$soon},
        [pscustomobject]@{id='b';tool='app';auto=$false;status='ready';title='동아리 활동 계획표 만들기';ended=$past;due=$past},
        [pscustomobject]@{id='c';tool='agy';auto=$true;status='reserved';title='연수 자료 오탈자 찾기';ended=$past;due=$soon})}
    Draw-Mini;Show-ResumeWindow;$mini.UpdateLayout();$R.win.UpdateLayout()
    if($R.line.Child.Text -notlike '*이어서 하기 1건*' -or $mini.ContextMenu.Items[8].Header -ne '끊긴 작업 이어서 하기…'){throw 'resume line'}
    $labels=@($R.win.FindName('body').Children|Where-Object {$_ -is [Windows.Controls.Border]}|ForEach-Object {$_.Child.Children|Where-Object {$_ -is [Windows.Controls.StackPanel]}|ForEach-Object {$_.Children[0].Content}})
    if(($labels -join '|') -ne '채워지면 알려 주기|이어서 할 문장 복사|예약 취소'){throw 'resume buttons'}
    foreach($part in @(@($mini,'line'),@($R.win,'window'))){
        $v=$part[0].Content;$shot=New-Object Windows.Media.Imaging.RenderTargetBitmap ([int]($v.ActualWidth*2)),([int]($v.ActualHeight*2)),192,192,([Windows.Media.PixelFormats]::Pbgra32)
        $shot.Render($v);$png=New-Object Windows.Media.Imaging.PngBitmapEncoder;$png.Frames.Add([Windows.Media.Imaging.BitmapFrame]::Create($shot))
        $output=[IO.File]::Create((Join-Path $env:TEMP "school-ai-resume-$($part[1]).png"));try{$png.Save($output)}finally{$output.Dispose()}
    }
    $R.win.Close();$R.ready=$false;$R.view=$null
    Invoke-Choice remove $A[0].id
    $A.Clear();Read-List;Start-Display
    if($stack.Children.Count -ne 1){throw 'deleted last visible'}
    $A.Clear(); Start-Display
    $w.UpdateLayout()
    $bmp=New-Object Windows.Media.Imaging.RenderTargetBitmap ([int]$w.Content.ActualWidth),([int]$w.Content.ActualHeight),96,96,([Windows.Media.PixelFormats]::Pbgra32)
    $w.Content.Background=$w.Background;$bmp.Render($w.Content)
    $enc=New-Object Windows.Media.Imaging.PngBitmapEncoder
    $enc.Frames.Add([Windows.Media.Imaging.BitmapFrame]::Create($bmp))
    $stream=[IO.File]::Create((Join-Path $env:TEMP 'school-ai-widget-test.png'))
    $enc.Save($stream);$stream.Close();$S.quit=$true;$w.Close();$mini.Close()
    'PASS';return
}
$single=New-Object Threading.Mutex($false,'Local\SchoolAIUsage')
if(!$single.WaitOne(0)){[void][Windows.MessageBox]::Show('이미 사용량 위젯이 열려 있습니다.');return}
Read-State
Start-Display
$timer=New-Object Windows.Threading.DispatcherTimer
$timer.Interval=[timespan]::FromSeconds(1)
$timer.Add_Tick({
    if($S.mode -eq 'widget'){Sync-GroupTheme}
    if($S.updater){
        if($S.updater.HasExited){
            $S.stopEvent.Dispose();$S.updater=$null
            $updateMenu.Header='업데이트 확인';$updateMenu.IsEnabled=$true
        }elseif($S.stopEvent.WaitOne(0) -and $S.mode -eq 'widget' -and !$S.login.Count){
            $mini.Close();return
        }
    }
    Check-Accounts
    $minute=[datetime]::UtcNow.ToString('yyyyMMddHHmm')
    if($minute -ne $S.minute -and $S.mode -eq 'widget'){$S.minute=$minute;Draw-Mini}
    if($ReadyId -and !$S.ready){
        $S.ready=$true
        try{[void][Threading.EventWaitHandle]::OpenExisting("Local\SchoolReady-$ReadyId").Set()}catch{}
    }
})
$timer.Start()
if($S.resume){try{Start-Resume}catch{Write-ResumeLog "시작 $($_.Exception.Message)"}}
# 막 업데이트했는데 새로 생긴 파일이 아직 없으면 한 번 더 받는다
if((!$ReadyId -or !(Test-Path -LiteralPath $resumeFile)) -and $A.Count){Check-Update}
try{[Windows.Threading.Dispatcher]::Run()}finally{$timer.Stop();if($S.resume){Stop-Resume};foreach($j in $S.jobs.Values){Remove-Job $j -Force}}
