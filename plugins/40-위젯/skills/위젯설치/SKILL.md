---
name: 위젯설치
description: 나이스·에듀파인 바로가기 위젯(widget/)과 AI 사용량 위젯(usage-widget.ps1)을 설치하고 시작 프로그램에 등록한다. "위젯 깔아 줘", "바로가기 위젯 설치해 줘", "사용량 위젯 켜 줘", "위젯 시작 프로그램에 넣어 줘" 라고 하면 실행.
---

# 위젯설치 — 바로가기 위젯과 사용량 위젯

## 1. 환경과 파일 확인

1. Windows PC인지 확인한다. 맥·리눅스 환경이면 «해당 없음»으로 안내한다.
2. 작업 폴더에 아래 파일이 있는지 확인한다.
   - 바로가기 위젯: `widget\install.ps1`, `widget\바로가기위젯.pyw`, `widget\바로가기_설정.py`, `widget\바로가기_설정창.pyw`, `widget\open_widget.cmd`
   - 사용량 위젯: `usage-widget.ps1`, `usage-widget-start.vbs`, `ai-pick.ps1`
3. `.venv\Scripts\python.exe`가 없으면 먼저 작업 폴더에서 `.\setup.ps1`을 실행해 파이썬 가상환경을 준비한다.

## 2. 나이스·에듀파인 바로가기 위젯 설치

바탕화면에 [나이스] [에듀파인] [문서등록대장] [공람] [검수] [복무] [포스터] 단추와 문서등록대장 키워드 알림을 띄운다.

1. 설정이 이미 있는지 가려서 확인한다:
   ```powershell
   .\.venv\Scripts\python.exe -X utf8 show_config.py
   ```
2. 설정이 없거나 바로가기를 새로 만들어야 하면, 선생님이 직접 지역·인증서 이름·인증서 암호·출근/퇴근 시각·연락처를 입력하도록 설정 창을 연다.
   - 마우스 설정 창(처음 설치): 작업 폴더에서 `.\widget\install.ps1` 실행
   - 터미널 설정 + 바탕화면·시작 프로그램 바로가기 생성:
     ```powershell
     .\.venv\Scripts\python.exe -X utf8 widget\바로가기_설정.py
     ```
   - 저장을 마치면 `make_shortcuts()`가 바탕화면과 시작 프로그램(`Startup`) 폴더에 **`나이스 에듀파인 바로가기.lnk`**를 자동으로 만든다.
3. 설정이 이미 있고 위젯만 바로 띄우려면 탐색기를 거쳐 실행한다:
   ```powershell
   Start-Process explorer.exe -ArgumentList "<작업 폴더 전체 경로>\widget\open_widget.cmd"
   ```
4. **주의**: 바로가기 위젯은 **학교망(랜선 업무망)** 기준이며 EVPN을 자동으로 켜 주지 않는다.

## 3. AI 사용량 위젯 설치 및 시작 프로그램 등록

안티그래비티(PC 안의 안티그래비티 데몬)와 코덱스(ChatGPT) 남은 한도를 바탕화면에 표시한다.

1. **창 없이 바로 띄우기**:
   ```powershell
   Start-Process explorer.exe -ArgumentList "<작업 폴더 전체 경로>\usage-widget-start.vbs"
   ```
   (`usage-widget-start.vbs`가 검은 파워셸 창 없이 `usage-widget.ps1`을 실행한다.)
2. **시작 프로그램 등록** (컴퓨터를 켤 때 자동 실행 — 등록 전 대상 경로를 보여 주고 선생님이 «예»라고 답한 뒤 실행):
   - 시작 프로그램 폴더(`%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup`)에 `AI 사용량 위젯.lnk` 바로가기를 만든다.
   - 대상: `wscript.exe` / 인자: `"<작업 폴더 전체 경로>\usage-widget-start.vbs"` / 작업 폴더: `<작업 폴더 전체 경로>`.
   ```powershell
   $startup = [Environment]::GetFolderPath('Startup')
   $s = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $startup 'AI 사용량 위젯.lnk'))
   $s.TargetPath = 'wscript.exe'
   $s.Arguments = '"<작업 폴더 전체 경로>\usage-widget-start.vbs"'
   $s.WorkingDirectory = '<작업 폴더 전체 경로>'
   $s.Save()
   ```
3. **선생님 차례(계정 연결)**: 코덱스 한도 표시가 필요하면 위젯 오른쪽 클릭 메뉴에서 선생님이 직접 로그인한다. 안티그래비티 한도는 안티그래비티가 켜져 있을 때 읽힌다.
4. 안티그래비티·코덱스 전용 배포판 화면 정리와 `agy usage --json` 직접 연동은 **(실측 후 확정)**.

## 4. 시간표·출결 달력 위젯

- 출결 확장판(`widget\바로가기위젯_출결.pyw`) 연동과 시간표 단독 위젯 설치 절차는 저장소에 별도 설치 스크립트가 없어 추후 정리한다. **(실측 후 확정)**

## 5. 설치 확인

1. 시작 프로그램 폴더(`%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup`)에 만든 `.lnk` 파일이 실제로 생겼는지 확인하고 파일 존재 여부로 보고한다.
2. 바탕화면에 위젯 창이 떴는지 선생님께 확인을 요청한다.
3. 설정 확인 시 `show_config.py` 결과에서 연락처·인증서 이름 값은 다시 출력하지 않고 «설정됨 / 설정 안 됨»으로만 안내한다.

## 꼭 지킬 것

- 인증서 이름, 비밀번호, 연락처, 이메일, 학교 이름은 채팅창에 입력받지 않고 설정 창과 Windows 자격 증명 관리자에서만 다루며, 화면·대화·저장소에 적지 않는다.
- 학생 이름은 건수로만 보고한다.
- 계정 구분 파일(`usage-widget-accounts.json`), 코덱스 로그인 폴더(`codex-personal/`, `codex-business/`), 로그는 저장소 밖이나 `.gitignore` 상태로 유지하고 깃에 절대 올리지 않는다.
- 시작 프로그램 등록, 기존 바로가기 덮어쓰기, 위젯 파일 삭제 전에는 대상 경로를 미리 보여 주고 선생님이 «예»라고 답한 뒤에만 실행한다.
