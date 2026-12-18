# 예전 바로 가기도 같은 위젯으로 연결한다.
param([ValidateSet('personal','business')][string]$LoginAccount,[switch]$TestUI)
$widget=Join-Path $PSScriptRoot 'usage\widget.ps1'
if(!(Test-Path -LiteralPath $widget)){
    $widget=Join-Path $env:LOCALAPPDATA 'school-usage-widget\usage\widget.ps1'
}
if(!(Test-Path -LiteralPath $widget)){throw 'usage 폴더 전체를 함께 설치해 주세요.'}
if($LoginAccount){
    Write-Host '위젯 우클릭 → 계정 관리 → GPT에서 작업 공간에 맞는 계정을 선택해 로그인하세요.'
}
& $widget -TestUI:$TestUI
