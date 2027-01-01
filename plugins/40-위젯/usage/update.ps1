param([int]$OwnerId,[ValidatePattern('^[a-f0-9]{32}\z')][string]$Ticket,[switch]$Manual)
$ErrorActionPreference='Stop'
$live=Join-Path $env:LOCALAPPDATA 'school-usage-widget\usage'
if($PSScriptRoot -ne $live -or !$Ticket -or !$OwnerId){return}
$parent=Split-Path $live
$stage=Join-Path $parent "pending-$Ticket"
$backup=Join-Path $parent ("backup-"+(Get-Date -Format yyyyMMdd-HHmmss)+"-$Ticket")
$log=Join-Path $parent 'update.log'
$api='https://api.github.com/repos/jeongsukim87/school-agy-kit/git'
$files=@('widget.ps1','provider.ps1','state.ps1','ag-query.ps1','update.ps1','resume.ps1','resume_jobs.py','start.vbs','icons/ag.png','icons/claude.png','icons/codex.png')
function Report($status,$message){
    try{
        if((Test-Path $log) -and (Get-Item $log).Length -gt 65536){[IO.File]::WriteAllText($log,'')}
        Add-Content $log "$(Get-Date -Format s) $status $revision" -Encoding UTF8
    }catch{}
    if($Manual){Add-Type -AssemblyName PresentationFramework;[void][Windows.MessageBox]::Show($message,'AI 사용량 업데이트')}
}
function Get-BlobId([byte[]]$bytes){
    $header=[Text.Encoding]::ASCII.GetBytes("blob "+$bytes.Length+[char]0)
    $hash=[Security.Cryptography.SHA1]::Create()
    try{
        [void]$hash.TransformBlock($header,0,$header.Length,$header,0)
        [void]$hash.TransformFinalBlock($bytes,0,$bytes.Length)
        return [BitConverter]::ToString($hash.Hash).Replace('-','').ToLowerInvariant()
    }finally{$hash.Dispose()}
}
function Request-Source($suffix){
    Invoke-RestMethod -Uri "$api/$suffix" -Headers @{'Cache-Control'='no-cache'} -UserAgent 'SchoolUsageWidget' -TimeoutSec 10 -MaximumRedirection 0
}
function Prepare-Update {
    [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12
    $tree=Request-Source 'trees/main?recursive=1'
    if($tree.truncated -or !$tree.tree){throw 'tree'}
    $script:revision=$tree.sha
    $changed=$false
    foreach($file in $files){
        $node=@($tree.tree|Where-Object path -CEQ "plugins/40-위젯/usage/$file")
        if($node.Count -ne 1 -or $node[0].mode -ne '100644' -or $node[0].sha -notmatch '^[a-f0-9]{40}\z' -or $node[0].size -gt 2097152){throw 'manifest'}
        $sha=$node[0].sha
        $path=Join-Path $live $file
        # 새로 생긴 파일은 아직 없을 수 있다
        $bytes=[byte[]]@()
        if(Test-Path -LiteralPath $path){
            if((Get-Item -LiteralPath $path -Force).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'link'}
            $bytes=[IO.File]::ReadAllBytes($path)
        }
        if($file -notlike '*.png'){
            $text=[Text.Encoding]::UTF8.GetString($bytes).Replace(([string][char]13+[char]10),[string][char]10)
            $bytes=[Text.Encoding]::UTF8.GetBytes($text)
        }
        if((Get-BlobId $bytes) -ne $sha){
            $blob=Request-Source "blobs/$sha"
            $bytes=[Convert]::FromBase64String($blob.content)
            if($bytes.Length -ne $node[0].size -or (Get-BlobId $bytes) -ne $sha){throw 'hash'}
            $changed=$true
        }
        $target=Join-Path $stage $file
        [IO.File]::WriteAllBytes($target,$bytes)
        if($file -like '*.ps1'){
            $tokens=$null;$errors=$null
            [void][Management.Automation.Language.Parser]::ParseFile($target,[ref]$tokens,[ref]$errors)
            if($errors){throw 'syntax'}
        }
    }
    return $changed
}
function Start-Widget {
    $argsLine='-NoProfile -STA -ExecutionPolicy Bypass -WindowStyle Hidden -File "'+$live+'\widget.ps1" -ReadyId '+$Ticket
    return Start-Process "$PSHOME\powershell.exe" -WindowStyle Hidden -WorkingDirectory $parent -ArgumentList $argsLine -PassThru
}
function Install-Update {
    $owner=Get-Process -Id $OwnerId
    $stop=[Threading.EventWaitHandle]::OpenExisting("Local\SchoolStop-$Ticket")
    $ready=New-Object Threading.EventWaitHandle $false,AutoReset,"Local\SchoolReady-$Ticket"
    [void][IO.Directory]::CreateDirectory("$backup\icons")
    foreach($file in $files){if(Test-Path -LiteralPath (Join-Path $live $file)){[IO.File]::Copy((Join-Path $live $file),(Join-Path $backup $file))}}
    [void]$stop.Set()
    if(!$owner.WaitForExit(20000)){Report 'deferred' '계정 설정을 마치고 다음 실행 때 다시 확인하세요.';return}
    $written=New-Object Collections.ArrayList
    try{
        foreach($file in $files){
            $to=Join-Path $live $file
            if(Test-Path -LiteralPath $to){[IO.File]::Replace((Join-Path $stage $file),$to,[NullString]::Value)}else{[IO.File]::Move((Join-Path $stage $file),$to)}
            [void]$written.Add($file)
        }
        $child=Start-Widget
        for($i=0;$i -lt 60;$i++){
            if($ready.WaitOne(500)){Report 'updated' '업데이트를 완료했습니다.';return}
            if($child.HasExited){break}
        }
        throw 'startup'
    }catch{
        if($child -and !$child.HasExited){$child.Kill();$child.WaitForExit()}
        foreach($file in $written){
            $from=Join-Path $backup $file
            if(Test-Path -LiteralPath $from){[IO.File]::Copy($from,(Join-Path $live $file),$true)}else{[IO.File]::Delete((Join-Path $live $file))}
        }
        [void](Start-Widget)
        Report 'rollback' '새 버전 실행에 실패해 이전 버전으로 복구했습니다.'
    }
}
try{
    foreach($folder in @($parent,$live,"$live\icons")){
        if((Get-Item -LiteralPath $folder -Force).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'link'}
    }
    if(Test-Path $stage){throw 'stage'}
    [void][IO.Directory]::CreateDirectory("$stage\icons")
    $created=$true
    if(Prepare-Update){Install-Update}else{Report 'current' '최신 버전을 사용 중입니다.'}
}catch{
    Report 'failed' '업데이트를 확인하지 못했습니다. 인터넷 연결과 GitHub 접속 상태를 확인하세요.'
}finally{
    if($created){
        foreach($file in $files){[IO.File]::Delete((Join-Path $stage $file))}
        if(Test-Path "$stage\icons"){[IO.Directory]::Delete("$stage\icons")}
        if(Test-Path $stage){[IO.Directory]::Delete($stage)}
    }
}
