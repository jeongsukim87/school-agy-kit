---
name: 업무포털준비
description: "업무포털 설정을 준비하거나 확인한다. «업무포털 준비해 줘», «설정 확인해 줘», «인증서 설정 다시 할래»라고 하면 실행한다."
---

# 업무포털 준비

작업 폴더를 열고 그 폴더를 기준으로 실행한다. 연락처, 인증서 이름과 비밀번호는 선생님이 설정 마법사의 터미널에 직접 입력한다. 비밀번호는 Windows 자격 증명 관리자(keyring)에 맡긴다.

```powershell
.\.venv\Scripts\python.exe -X utf8 setup_wizard.py
.\.venv\Scripts\python.exe -X utf8 show_config.py
.\.venv\Scripts\python.exe -X utf8 fix_cert.py
```

1. 최초 설정은 `setup_wizard.py`를 선생님이 볼 수 있는 터미널에서 실행하고 시간 제한을 10분으로 준다. 인증서 이름과 비밀번호만 다시 설정할 때는 `fix_cert.py`를 실행한다.
2. 터미널 명령이 먼저 시간 초과돼도 별도의 설정 창은 계속 열려 있을 수 있다. 선생님이 «설정 끝났어» 또는 «창이 닫혔어»라고 하면 `show_config.py`로 저장 여부를 확인한 뒤 이어 간다.
3. 설정 파일을 직접 열거나 내용을 출력하지 않는다. 확인은 `show_config.py`로만 하고 항목마다 «설정됨» 또는 «설정 안 됨»으로 알린다.
4. 창이 계속 즉시 닫히면 새 창을 반복해서 띄우지 않는다. 선생님이 Windows에서 PowerShell을 직접 열고 작업 폴더로 이동한 뒤 아래 명령을 실행하도록 안내한다. 작업 폴더가 바탕화면의 `obsidian`이 아니면 실제 위치를 쓴다.

```powershell
Set-Location -LiteralPath "$([Environment]::GetFolderPath('Desktop'))\obsidian"
.\.venv\Scripts\python.exe -X utf8 setup_wizard.py
```

«출결 연결해 줘»는 건너뛴 구글 캘린더 설정을 잇는 요청이다. 작업 폴더에 `oauth_client.json`이 없으면 그 폴더의 `docs/02_구글-연동.md`에 따라 선생님이 열쇠 파일을 준비한다. 파일이 있으면 아래 명령을 실행한다. 별도 입력용 터미널 없이 구글 로그인 창이 열리면 선생님이 직접 로그인한다. 끝나면 `show_config.py`로 확인하고 앱을 다시 시작하도록 안내한다.

```powershell
.\.venv\Scripts\python.exe -X utf8 setup_wizard.py --calendar
```

## 꼭 지킬 것

- 학생 이름·번호·출결 사유는 가리고 학생 자료는 건수로만 말한다. 연락처·인증서 이름·학교 이름·비밀번호는 화면이나 대화에 옮기지 않는다. 개인정보와 자격증명은 깃에 올리지 않는다.
- 보내기·상신·결재요청·지우기는 대상과 내용을 개인정보를 가려 먼저 보여 주고 선생님이 «예»라고 답한 뒤에만 실행한다.
