---
name: 업무포털준비
description: "업무포털 설정을 준비하거나 확인한다. «업무포털 준비해 줘», «설정 확인해 줘», «인증서 설정 다시 할래»라고 하면 실행한다."
---

# 업무포털 준비

최초 설정과 인증서 재설정은 선생님이 직접 연 **Windows PowerShell**에서 `setup_wizard.py`로 진행한다. 시작 메뉴에서 Windows PowerShell을 검색해 열고, 바탕화면의 `Anti_obsidian`이 작업 폴더라면 아래 명령을 차례로 실행하도록 안내한다. 다른 작업 폴더를 쓰면 첫 줄의 위치를 바꾼다.

- 인증서 이름과 연락처는 이 창에서만 입력한다. 비밀번호를 쳐도 별표가 보이지 않는 것이 정상이다. 비밀번호는 Windows 자격 증명 관리자(keyring)에 저장된다.
- `fix_cert.py`는 대화형 입력과 인증서 이름 평문 출력이 있어 실행하지 않는다.
- 마법사가 끝나면 같은 창에서 `show_config.py`로 확인한다. 학교 이름과 개인 경로도 표시되므로 출력·캡처는 공유하지 않고 항목별 «설정됨» 또는 «설정 안 됨»만 알려 준다.

```powershell
Set-Location -LiteralPath "$([Environment]::GetFolderPath('Desktop'))\Anti_obsidian"
.\.venv\Scripts\python.exe -X utf8 setup_wizard.py
.\.venv\Scripts\python.exe -X utf8 show_config.py
```

«출결 연결해 줘»는 건너뛴 구글 캘린더 설정을 잇는 요청이다. 작업 폴더에 `oauth_client.json`이 없으면 그 폴더의 `docs/02_구글-연동.md`에 따라 선생님이 열쇠 파일을 준비한다. 파일이 있으면 누락된 분류 캘린더를 생성할 수 있음을 설명하고 «예»를 받은 뒤 선생님이 같은 PowerShell 창에서 아래 명령을 실행하고, 구글 로그인 창이 열리면 직접 로그인한다. 끝나면 같은 PowerShell 창에서 `show_config.py`로 확인하고 안티그래비티를 다시 시작한다.

```powershell
.\.venv\Scripts\python.exe -X utf8 setup_wizard.py --calendar
```

## 꼭 지킬 것

- 학생 이름·번호·출결 사유는 가리고 학생 자료는 건수로만 말한다. 연락처·인증서 이름·학교 이름·비밀번호는 화면이나 대화에 옮기지 않는다. 개인정보와 자격증명은 깃에 올리지 않는다.
- 보내기·상신·결재요청·지우기는 대상과 내용을 개인정보를 가려 먼저 보여 주고 선생님이 «예»라고 답한 뒤에만 실행한다.

## 중간에 창이 닫히면

마법사에는 10분을 둔다. «창이 닫혔어요»라고 하면 다시 설정하기 전에 직접 연 PowerShell에서 `show_config.py`로 저장 여부만 확인한다. 창이 바로 사라지면 위 세 줄을 기존 PowerShell에서 한 줄씩 실행한다. 첫 줄이 실패하면 멈추고 실제 업무 폴더를 탐색기에서 열어 주소창에 `powershell`을 입력한다.
복무만 쓸 때는 구글 연결을 건너뛸 수 있다. 출결은 본인 계정에 9개가 연결됐는지 따로 확인한다. 마법사에서도 생성 전에 동의를 받는다. 인증서 설정이 남아 있으면 구글 오류만 해결하고 `--calendar`로 이어 간다.
