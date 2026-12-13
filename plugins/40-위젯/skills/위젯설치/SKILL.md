---
name: 위젯설치
description: 나이스·에듀파인 바로가기 위젯(widget/)과 AI 사용량 위젯(usage-widget.ps1)을 설치하고 시작 프로그램에 등록한다. "위젯 깔아 줘", "바로가기 위젯 설치해 줘", "사용량 위젯 켜 줘", "위젯 시작 프로그램에 넣어 줘" 라고 하면 실행.
---

# 위젯설치 — 바로가기 위젯과 사용량 위젯

**AI 사용량 위젯의 안티그래비티용 설치·자동 판정은 아직 준비 중(실측 후 확정).** 안티판 판정은 `agy usage --json` 기준, 실측 후 확정. 나이스·에듀파인 바로가기 위젯은 아래 절차를 따른다.

## 1. 환경과 파일 확인

1. Windows PC인지 확인한다.
2. 작업 폴더에서 `widget\바로가기위젯.pyw`, `widget\바로가기_설정.py`, `widget\바로가기_설정창.pyw`, `widget\open_widget.cmd`를 확인한다.
3. 가상환경의 `python.exe`와 `pythonw.exe`가 있고 의존성을 읽을 수 있으면 설치를 반복하지 않는다. 준비가 필요할 때만 선생님께 시작 메뉴에서 **Windows PowerShell**을 직접 열고 작업 폴더로 이동한 뒤 `.\setup.ps1 -Widget`을 실행하도록 안내한다. `widget\install.ps1`은 준비 작업을 다시 실행하고 실패 시 입력을 기다리므로 에이전트 실행에 사용하지 않는다.

## 2. 나이스·에듀파인 바로가기 위젯 설치

바탕화면에 [나이스] [에듀파인] [문서등록대장] [공람] [검수] [복무] [포스터] 단추와 문서등록대장 키워드 알림을 띄운다.

1. 선생님이 직접 연 PowerShell에서 `.\.venv\Scripts\python.exe -X utf8 show_config.py`로 설정 여부만 확인한다.
2. 설정이 없거나 바로가기를 새로 만들어야 하면, 선생님이 직접 지역·인증서 이름·인증서 암호·출근/퇴근 시각·연락처를 입력하도록 설정 창을 연다.
   - 설정 창에서만 입력하도록 안내한다. 터미널용 `바로가기_설정.py`는 입력을 기다리고 연락처를 그대로 표시하므로 실행하지 않는다.
   - 바로가기 생성으로 바탕화면과 시작 프로그램이 바뀐다는 점을 미리 보여 주고 «예»를 받는다. 작업 폴더에서 설정 창을 연다.

     ```powershell
     $widgetFolder = Join-Path (Get-Location).Path 'widget'
     $settingsWindow = Join-Path $widgetFolder '바로가기_설정창.pyw'
     $windowPython = Join-Path (Get-Location).Path '.venv\Scripts\pythonw.exe'
     Start-Process -FilePath $windowPython -ArgumentList ('"' + $settingsWindow + '"') -WorkingDirectory $widgetFolder
     ```
   - 저장을 마치면 `make_shortcuts()`가 바탕화면과 시작 프로그램(`Startup`) 폴더에 **`나이스 에듀파인 바로가기.lnk`**를 자동으로 만든다.
3. 설정이 이미 있고 위젯만 바로 띄우려면 탐색기를 거쳐 실행한다:
   ```powershell
   $launcher = Join-Path (Get-Location).Path 'widget\open_widget.cmd'
   Start-Process -FilePath explorer.exe -ArgumentList ('"' + $launcher + '"')
   ```
4. 작업 폴더의 `widget/widget_connection.py`가 있고 위젯에 접속 메뉴가 보이는지 확인한다. 메뉴가 없는 기존 설치는 업무망 전용으로 안내한다. 기존 폴더에 파일을 덮어쓰거나 별도 위젯을 만들지 않는다.
5. 새로 설치하면 기존 위젯 왼쪽에 **업무망 ▾** 메뉴가 생깁니다. 학교 업무망에서는 **업무망**을, 밖에서는 EVPN 설정을 마친 뒤 **EVPN**을 고르고 평소 쓰던 바로가기를 누르세요. 마지막 선택은 유지됩니다. 별도 위젯을 설치할 필요가 없습니다.
6. EVPN 모드는 연결 후 최대 6분간 사용합니다. 작업을 마치면 **EVPN ▾ → 위젯의 EVPN 사용 종료**를 누르세요. 위젯에서 새로 연결한 경우에만 연결을 끊습니다. 직접 연결해 둔 EVPN은 직접 종료하세요. 미리 열기와 키워드 자동 조회는 업무망 모드에서만 동작합니다. 실제 로그인은 사용자가 직접 단추를 눌러 시작한다.

## 3. AI 사용량 확인

작업 폴더의 기존 `usage-widget.ps1`은 안티그래비티용 판정 기준과 화면 구성이 확정되기 전 버전이다. 그 위젯과 추천값에 의존하거나 시작 프로그램에 등록하지 않는다.

안티그래비티 사용량을 확인할 때는 아래 명령의 출력을 변수에 받고, 계정 정보가 빠진 한도·갱신 시각만 보고한다. 이 PC의 `agy` 1.5.29에서는 JSON 응답을 받지 못했다. 명령이 지원되지 않거나 값을 해석할 수 없으면 «확인 안 됨»으로 표시한다. 안티그래비티의 Settings(설정) → Models(모델)에서 직접 확인할 수 있다.

선택(있는 분만) · 코덱스 한도는 선생님이 코덱스 사용량 화면에서 직접 확인한다.

```powershell
$usageOutput = & "$env:USERPROFILE\.gemini\bin\agy.exe" usage --json 2>$null
```

## 4. 시간표·출결 달력 위젯

시간표·출결 달력 위젯의 설치 절차는 아직 준비 중(실측 후 확정)이다.

## 5. 설치 확인

1. 시작 프로그램 폴더(`$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup`)에 만든 `.lnk` 파일이 실제로 생겼는지 확인하고 파일 존재 여부로 보고한다.
2. 바탕화면에 위젯 창이 떴는지 선생님께 확인을 요청한다.
3. 설정 확인 시 선생님이 직접 연 PowerShell에서 `show_config.py` 결과 중 연락처·인증서 이름 값은 다시 출력하지 않고 «설정됨 / 설정 안 됨»으로만 안내한다.

## 꼭 지킬 것

- 인증서 이름, 비밀번호, 연락처, 이메일, 학교 이름은 채팅창에 입력받지 않고 설정 창과 Windows 자격 증명 관리자에서만 다루며, 화면·대화·저장소에 적지 않는다.
- 학생 이름은 건수로만 보고한다.
- 계정 구분 파일(`usage-widget-accounts.json`), 코덱스 로그인 폴더(`codex-personal/`, `codex-business/`), 로그는 저장소 밖이나 `.gitignore` 상태로 유지하고 깃에 절대 올리지 않는다.
- 시작 프로그램 등록, 기존 바로가기 덮어쓰기, 위젯 파일 삭제 전에는 대상 경로를 미리 보여 주고 선생님이 «예»라고 답한 뒤에만 실행한다.
