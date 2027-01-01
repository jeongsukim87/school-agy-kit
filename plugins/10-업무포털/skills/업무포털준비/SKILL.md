---
name: 업무포털준비
description: "업무포털 설정을 준비하거나 확인한다. «업무포털 준비해 줘», «설정 확인해 줘», «인증서 설정 다시 할래»라고 하면 실행한다."
---

# 업무포털 준비

최초 설정과 인증서 재설정은 `setup_wizard.py`로 진행한다. **AI가 아래 명령으로 새 검은 창을 띄우고, 선생님은 그 창에 답만 입력한다.** 대화 안쪽 터미널에서 `setup_wizard.py`를 바로 돌리지 않는다 — 질문이 선생님께 보이지 않는 곳에서 기다릴 수 있다. 작업 폴더가 바탕화면의 `Anti_obsidian`이 아니면 첫 줄의 위치를 바꾼다.

- 인증서 이름과 연락처는 이 창에서만 입력한다. 비밀번호를 쳐도 별표가 보이지 않는 것이 정상이다. 비밀번호는 Windows 자격 증명 관리자(keyring)에 저장된다.
- `fix_cert.py`는 대화형 입력과 인증서 이름 평문 출력이 있어 실행하지 않는다.
- 띄운 뒤 «작업표시줄에 새로 생긴 검은 창을 눌러 답을 입력하고, 끝나면 “입력했어”라고 보내 주세요»라고 안내하고 기다린다. 입력하는 동안 그 창을 읽거나 촬영하지 않는다.
- 선생님이 마쳤다고 하면 아래 «설정 확인» 명령으로 본다. `show_config.py`를 그대로 돌리면 학교 이름과 개인 경로가 대화에 남으므로 값은 빼고 «설정됨» 또는 «설정 안 됨»만 나오게 한다.

```powershell
$work = Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'Anti_obsidian'
$env:NEIS_WIZARD_WINDOW = '1'
Start-Process -FilePath "$work\.venv\Scripts\python.exe" -ArgumentList '-X','utf8','setup_wizard.py' -WorkingDirectory $work
Remove-Item Env:NEIS_WIZARD_WINDOW
```

설정 확인 (값은 나오지 않는다):

```powershell
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
& .\.venv\Scripts\python.exe -X utf8 show_config.py | ForEach-Object {
    if ($_ -match '^\s+(\S.*?)\s*:\s*(.*)$' -and $Matches[1] -ne '파일') {
        $name = $Matches[1]; $value = $Matches[2].Trim()
        if ($name -eq '출결 캘린더') { "$name $value" }
        elseif (!$value -or $value -match '없음|안 넣음' -or $value -eq '학년 반') { "$name 설정 안 됨" }
        else { "$name 설정됨" }
    }
}
```

«출결 연결해 줘»는 건너뛴 구글 캘린더 설정을 잇는 요청이다. 작업 폴더에 `oauth_client.json`이 없으면 «구글연결» 스킬 1절대로 이미 받은 열쇠를 찾아 복사하고, 그래도 없을 때만 2절로 새로 만든다. 파일이 있으면 누락된 분류 캘린더를 생성할 수 있음을 설명하고 «예»를 받은 뒤 작업 폴더에서 아래 명령을 실행한다. 구글 로그인 창이 열리면 선생님이 직접 로그인하고 권한 화면에서 **[모두 선택]**에 체크한다. 끝나면 «설정 확인» 명령으로 본다. 안티그래비티를 껐다 켤 필요는 없다.

```powershell
.\.venv\Scripts\python.exe -X utf8 setup_wizard.py --calendar
```

## 꼭 지킬 것

- 학생 이름·번호·출결 사유는 가리고 학생 자료는 건수로만 말한다. 연락처·인증서 이름·학교 이름·비밀번호는 화면이나 대화에 옮기지 않는다. 개인정보와 자격증명은 깃에 올리지 않는다.
- 보내기·상신·결재요청·지우기는 대상과 내용을 개인정보를 가려 먼저 보여 주고 선생님이 «예»라고 답한 뒤에만 실행한다.

## 창이 안 뜨거나 중간에 닫히면

- «창이 안 떠요»라고 하면 먼저 작업표시줄에 새 검은 창이 숨어 있는지 봐 달라고 한다. 없으면 `setup_wizard.py`를 실행 중인 프로세스가 있는지 확인한다. 있으면 그 프로세스만 끝내고 위 명령으로 한 번 다시 띄운다. 창을 여러 개 띄우지 않는다.
- «창이 닫혔어요»라고 하면 다시 설정하기 전에 «설정 확인» 명령으로 저장 여부부터 확인한다. 정상으로 끝난 창은 20초 뒤 저절로 닫힌다.
- 다시 띄워도 창이 바로 사라지면 선생님이 시작 메뉴에서 **Windows PowerShell**을 열고 아래 두 줄을 한 줄씩 실행하게 한다.

```powershell
Set-Location -LiteralPath "$([Environment]::GetFolderPath('DesktopDirectory'))\Anti_obsidian"
.\.venv\Scripts\python.exe -X utf8 setup_wizard.py
```

복무만 쓸 때는 구글 연결을 건너뛸 수 있다. 출결은 본인 계정에 9개가 연결됐는지 따로 확인한다. 마법사에서도 생성 전에 동의를 받는다. 인증서 설정이 남아 있으면 구글 오류만 해결하고 `--calendar`로 이어 간다.
