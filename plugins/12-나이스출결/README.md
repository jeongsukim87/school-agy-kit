구글 캘린더에 학생 출결을 기록하고 나이스 입력, 월마감, 근태 색인과 인쇄를 돕습니다.
`/기능 출결`로 켜고 «출결 캘린더에 넣어 줘» 또는 «이번 달 출결 마감해 줘»라고 말하세요.
작업 폴더와 가상환경, 본인 나이스, 연결된 구글 캘린더가 필요합니다. 근태 색인과 인쇄에는 한글과 프린터를 준비하세요.
## 출결 MCP 등록

플러그인을 켠 뒤, 가상환경과 구글 캘린더 연결을 준비한 **작업 폴더**에서 Windows PowerShell을 열고 아래 명령을 한 번 실행하세요. 기존 같은 이름의 서버가 있으면 변경 전 확인을 받으세요. 등록 경로는 현재 작업 폴더에서 계산하므로 경로에 공백이 있어도 사용할 수 있습니다.

```powershell
$workRoot = (Get-Location).Path
$calPython = Join-Path $workRoot '.venv\Scripts\python.exe'
$calServer = Join-Path $workRoot 'mcp_server.py'
if ((Test-Path -LiteralPath $calPython -PathType Leaf) -and (Test-Path -LiteralPath $calServer -PathType Leaf)) {
    & "$env:USERPROFILE\.gemini\bin\agy.exe" mcp add school-attendance-cal -- $calPython -X utf8 $calServer
    if ($LASTEXITCODE -ne 0) { throw "등록 실패. agy mcp add --help와 업무 폴더를 확인하세요." }
} else {
    Write-Output '작업 폴더에서 .venv와 mcp_server.py를 준비한 뒤 다시 실행하세요.'
}
```

안티그래비티를 다시 열고 `check_attendance_calendars`로 연결을 확인하세요. 캘린더는 만들거나 수정하지 않으며 결과는 상태와 건수만 알려 주세요. 작업 폴더를 옮기면 새 위치에서 등록 명령을 다시 실행하세요.
