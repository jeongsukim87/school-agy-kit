# 학교업무 키트 · 안티그래비티판

윈도우에서 안티그래비티가 지시를 받고 직접 실행한 뒤 결과를 확인합니다. MCP와 구글 등 모든 연결도 안티그래비티가 맡습니다. 기본 실습과 점검에는 별도 AI 구독이 필요 없습니다.

윈도우에서 안티그래비티로 나이스·에듀파인 등 학교업무를 돕는 연수용 키트입니다.  
바탕화면의 `Anti_obsidian` 작업 폴더에 파이썬 업무 도구를 두고, 안티그래비티에 플러그인을 설치합니다.  
첫 프롬프트를 보내면 플러그인 12개를 한 번에 설치하고, `/점검`으로 준비 상태를 봅니다.

## 설치 순서

**연수 전**에 크롬과 안티그래비티를 설치하고, 2단계 인증을 켠 개인 Google 계정으로 로그인하세요. 입력칸이 보이면 사전 준비는 끝입니다. Git과 파이썬은 안티가 확인해서 없으면 설치합니다. 업무 폴더도 설치기가 만듭니다.

### 연수 당일 · 첫 프롬프트 보내기

1. 안티그래비티 **설정(Settings) → 권한(Permissions) → 이 컴퓨터(This computer)** 를 **터보(Turbo)** 로 바꿉니다. 기관에서 허용한 본인 PC에서만 하세요.
2. 새 대화의 입력칸 오른쪽 아래가 **터보**인지 보고, 아래 상자를 통째로 보냅니다. 폴더는 미리 만들지 않습니다.
3. 비밀번호와 윈도우 **[예]** 는 직접 누릅니다. 나이스 인증서 프로그램은 2-5에서 설치합니다.

~~~text
이 윈도우 PC에 연수용 안티그래비티 키트를 설치하고, 실제로 준비됐는지 네가 확인해 줘. 명령 실행과 결과 확인은 네가 맡아 줘. 나는 로그인·암호 입력·윈도우 승인을 직접 할게.

1. 먼저 읽기만 해 줘. PowerShell에서 [Environment]::GetFolderPath('DesktopDirectory')로 실제 바탕화면을 찾아. 현재 열린 폴더에 설치하지 마. 바탕화면의 school-agy-kit은 설치 도구, Anti_obsidian은 업무 폴더야. 폴더가 없으면 “새로 설치”로 분류하고, 기존 폴더만 출처를 확인해. git --version(안 보이면 C:\Program Files\Git\cmd\git.exe, C:\Program Files (x86)\Git\cmd\git.exe, "$env:LOCALAPPDATA\Programs\Git\cmd\git.exe" 존재 여부까지 함께 확인), winget --version, agy --version, uv --version을 각각 확인해. 도구를 실행할 권한이 없으면 가능한 것처럼 말하지 말고 필요한 권한과 누를 곳을 알려 줘.

2. 받을 주소와 설치 위치를 한 줄로 안내하고, 나에게 따로 묻지 말고 아래 순서대로 바로 끝까지 실행해 줘. 이미 확인된 항목은 건너뛰고, 직접 로그인·암호 입력·윈도우 승인이 필요할 때만 “선생님 차례”와 누를 곳을 알려 줘. 내가 마치면 그 단계부터 이어 가. 암호나 인증 코드는 채팅으로 받지 마.

3. Git 확인(이미 있으면 절대 다시 설치하지 마): 1단계에서 git --version이 되거나 기본 경로(C:\Program Files\Git\cmd\git.exe, C:\Program Files (x86)\Git\cmd\git.exe, "$env:LOCALAPPDATA\Programs\Git\cmd\git.exe") 중 어느 곳에서라도 git.exe가 확인되면 Git은 이미 설치된 것이므로 절대로 다시 설치하지 말고 건너뛰어(PATH에 아직 안 잡혔으면 확인한 git.exe의 폴더를 현재 PowerShell 세션의 $env:PATH에 추가해 바로 사용해). 정말로 위 경로 어디에도 Git이 없을 때만 winget이 있으면 winget install -e --id Git.Git --source winget --accept-source-agreements --accept-package-agreements 을 시도하고, winget이 없거나 설치가 실패·지연되면 바로 멈추고 나에게 https://git-scm.com/download/win (연수자료 0-2 ②)에서 직접 설치한 뒤 “Git 설치 끝”이라고 알려 달라고 안내해. 설치 직후 같은 창에서는 PATH가 안 바뀌므로 전체 경로(예: C:\Program Files\Git\cmd\git.exe)로 실행하거나 새 PowerShell 창을 열어 버전을 다시 확인해. agy가 안 보이면 "$env:USERPROFILE\.gemini\bin\agy.exe"가 있는지 확인하고 그 파일로 --version을 다시 확인해. 필요한 경우에만 그 파일의 install 명령으로 등록해. 설치와 확인은 같은 PowerShell 환경에서 진행해. Git 또는 agy를 확인할 수 없으면 원인과 다음 행동을 알려 주고 멈춰.

4. 설치 도구가 없으면 바탕화면에서 3단계에서 확인한 Git으로 git clone https://github.com/jeongsukim87/school-agy-kit.git school-agy-kit 을 실행해. 폴더가 이미 있으면 원격 origin이 같은 저장소인지 확인해. README.md의 설치 안내와 install.ps1을 확인하고 marketplace.json과 plugins 아래 12개 플러그인 폴더(00-기본~70-깃허브)가 모두 있는지 봐. widget-update\connection.patch와 widget-update\widget_connection.py는 키트에 포함된 경우에만 확인하고 없어도 중단하지 마. 이미 받아 둔 설치 도구에 업데이트가 필요하면 변경 사항이 없고 원격이 맞는지 확인하고, 내가 최신 받기에 따로 동의할 때만 git pull --ff-only 후 다시 검사해. 출처가 다르거나 파일이 빠졌으면 덮어쓰지 말고 알려 줘. Anti_obsidian 폴더가 이미 있으면 https://github.com/workcalmkite-hue/neis-automation-kit 출처와 setup.ps1, requirements.txt를 확인해. 없으면 빈 폴더도 만들지 마. 설치기가 업무 프로그램을 받아야 해.

5. 새 PowerShell 창에서 명령을 실행할 때마다 3단계에서 확인한 Git과 agy의 폴더를 먼저 $env:PATH에 더하고 agy.exe의 전체 경로를 $agyPath에 넣어. & $agyPath plugin list --json으로 연수 키트 12개 플러그인(school-basic, school-work-portal, school-neis-bokmu, school-neis-attendance, school-edufine, school-google, school-hwp, school-messenger, school-widget, school-codex, school-remote, school-github)의 등록 여부와 활성 상태를 확인해. 조회 실패를 미설치로 보지 마. 하나라도 미설치이거나 설치된 버전이 school-agy-kit의 plugin.json 버전보다 낮으면 방금 확인한 school-agy-kit 폴더에서 powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\install.ps1 -All -WorkRoot (Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'Anti_obsidian') 을 실행하고 끝날 때까지 기다려. 12개가 이미 모두 설치돼 있고 업무 환경만 빠졌다면 -All 대신 -PrepareOnly를 붙여 실행해. 설치됐는데 꺼져 있는 키트 플러그인은 각각 & $agyPath plugin enable <등록이름> 으로 켜 줘. 설치 실패 시 종료 코드와 개인정보를 뺀 오류 한 줄을 확인한 뒤 해당 단계에서 멈춰. 컴퓨터에 저장된 실행 정책을 바꾸거나 기존 파일을 삭제하지 마(명령에 붙은 -ExecutionPolicy는 이번 한 번에만 적용돼).

6. uv가 없으면 winget이 있을 때만 winget install -e --id astral-sh.uv --source winget --accept-source-agreements --accept-package-agreements 을 실행해. 설치 직후 같은 창에서는 PATH(윈도우가 명령을 찾는 폴더 목록)가 안 바뀌므로 전체 경로(예: & "$env:LOCALAPPDATA\Microsoft\WinGet\Links\uv.exe" --version)로 실행하거나 새 PowerShell 창을 열어 버전을 확인해. 업무 폴더의 .\.venv\Scripts\python.exe로 파이썬 버전과 Playwright의 Chromium 실행 파일이 존재하는지 확인해. neis_cert.py가 있으면 이 파이썬으로 neis_cert.py를 실행해 인증서 프로그램 설치 여부만 확인해. 없어도 괜찮으니 지금은 설치하지 말고 “2-5에서 준비합니다”라고만 알려 줘. 인증서 로그인이나 업무포털 접속은 하지 마.

7. 한글 문서를 읽고 고치는 도우미(hwp-mcp)도 지금 함께 등록해. 실제 문서는 열지 마. agy.exe($agyPath)와 uvx.exe($uvxPath)의 전체 경로를 찾고(uvx는 (Get-Command uvx.exe -ErrorAction SilentlyContinue).Source, "$env:LOCALAPPDATA\Microsoft\WinGet\Links\uvx.exe", "$env:USERPROFILE\.local\bin\uvx.exe" 순서), & $agyPath mcp list 에 hwp가 없을 때만 아래 두 줄로 한 번 등록해. 이미 있으면 그대로 둬.
$argsList = @('mcp','add','-e','UV_NATIVE_TLS=1','-e','UV_TLS_CA_STORE=system','hwp','--',$uvxPath,'--with','mcp==1.29.0','hwp-mcp'); & $agyPath @argsList
$env:UV_NATIVE_TLS='1'; $env:UV_TLS_CA_STORE='system'; & $uvxPath --with mcp==1.29.0 --from hwp-mcp python -c "print('ok')"
여기서 막히면 멈추지 말고 원인 한 줄만 적어 둔 뒤 8단계로 넘어가.

8. 새 PowerShell 창에서 명령을 실행할 때마다 3단계에서 확인한 Git과 agy의 폴더를 먼저 $env:PATH에 더하고 agy.exe의 전체 경로를 $agyPath에 넣어. & $agyPath plugin list --json을 다시 읽고 Git, agy, uv, 업무 폴더, 가상환경, Chromium, 키트 플러그인 12개 활성화(몇/12 켜짐), 한글 도우미(hwp) 등록, 위젯 파일과 인증서 프로그램을 각각 확인해. 업무 폴더가 비어 있지 않은지도 봐. 위젯은 widget\바로가기위젯.pyw(접속 방식 자동 선택 코드인 net_select 글자가 파일에 있는지)의 존재 여부만 확인하고 실행하지 마. 결과는 ‘항목 | 확인한 근거 | 완료·실패·미확인 | 다음 행동’으로 짧게 보여 줘. 실제로 확인한 것만 완료로 적어. 설치가 중단됐으면 다음에 붙여 넣을 재개 문장 한 줄도 줘. 모두 준비됐다면 “✅ 설치 완료! 안티는 끄지 말고, 이 대화에 2-3 문장을 이어서 보내세요.”라고 한 줄로 알려 줘. 껐다 켜기는 2-4에서 한 번만 할 거야.

[개인정보] 개인·학교 식별 정보, 인증 정보와 설정값은 화면·채팅·깃허브에 노출하지 마. 학생 정보는 이름 없이 건수로만 말하고, 내가 부탁한 표·초안·결과물은 그대로 보여 줘.
~~~

**«✅ 설치 완료!»** 가 나오면 안티를 끄지 말고 **같은 대화**에서 연수자료 2-3(구글 연결)을 이어서 하세요. 그다음 2-4에서 안티를 **한 번만** 껐다 켜고, 바탕화면의 **Anti_obsidian** 폴더를 열어 모두 점검합니다. 구글 연결을 하지 않는다면 바로 껐다 켠 뒤 **/점검**을 보내세요.

중간에 막히면 같은 대화에서 “막힌 단계부터 확인하고 이어서 해 줘.”라고 보내세요.

### 안 될 때만 — 직접 설치

Git과 agy가 준비됐고 키트를 받은 경우에만 키트 폴더에서 Windows PowerShell을 열고 `.\install.ps1`을 실행하세요. 기본 설치는 업무 환경과 00-기본을 준비합니다. 전체 설치는 `-All`, 선택 설치는 `-Only 10,11`을 붙입니다.

작업 폴더가 없으면 설치기가 [기본 업무 코드 저장소](https://github.com/workcalmkite-hue/neis-automation-kit)에서 받습니다. 강사가 별도 주소를 준 경우 `-WorkRepoUrl`로 주소를 지정합니다. 이미 있는 작업 폴더는 `setup.ps1`과 `requirements.txt`의 존재를 확인한 뒤 사용하므로 실행 전에 업무 코드 출처를 확인하세요.


## 막히면 여기서 다시 시작하세요

- `-Only`는 지정한 번호만 설치합니다. 처음부터 복무까지 쓰려면 `.\install.ps1 -Only 00,10,11`을 실행하세요. `-PrepareOnly`는 플러그인을 설치하지 않습니다. 설치기에 지정한 항목은 기존 설치본이 있으면 백업 후 재설치해 켭니다. `/점검`이나 개인정보 훅이 없으면 기본 설치 후 앱을 완전히 다시 여세요.
- 실행이 차단되면 파일 출처와 학교의 실행 정책을 확인하세요. 관리자 권한이나 정책 변경으로 우회하지 마세요. 다운로드 실패 때는 네트워크와 저장소 접근 권한을 확인하세요. 원본이 불명확한 기존 폴더는 실행하지 마세요.
- 파이썬 준비 실패 때는 새 PowerShell에서 `.\install.ps1 -PrepareOnly`로 확인하세요. 다른 업무 폴더는 매번 같은 `-WorkRoot` 전체 경로를 지정하세요. 기존 폴더는 고친 파일이 없을 때만 출장·시간표·품의 훑기 등 추가 기능(`work-update`)을 넣고, 바꾸기 전 파일은 `%LOCALAPPDATA%\school-agy-kit`에 백업합니다. 고친 파일이 있으면 그대로 둡니다.
- 중간에 실패하면 앞서 설치된 항목은 유지됩니다. `agy plugin list --json` 결과는 공유하지 말고 해당 항목만 확인하세요. 복구 실패 시 화면에 나온 `%TEMP%\school-agy-backup-…`을 탐색기 주소창에서 열고 강사와 함께 기존 버전부터 확인하세요.
- «출결 연결해 줘»로 캘린더를 준비한 다음 [출결 MCP 등록](plugins/12-나이스출결/README.md)을 진행하세요. `/기능`의 켜짐은 플러그인 상태만 뜻합니다. 기능별 로그인과 연결 확인이 남을 수 있습니다.

## 플러그인과 준비물

공통 준비물은 윈도우 PC, 크롬, 안티그래비티와 2단계 인증 설정을 마친 개인 Google 계정입니다. 인증서와 결재선은 직접 준비하세요.

| 이름 | 한 줄 설명 | 준비물 |
| --- | --- | --- |
| 00-기본 | 개인정보 보호 규칙과 `/점검`·`/기능`·`/의문`을 제공합니다. | 안티그래비티 CLI(`agy`), 작업 폴더 |
| 10-업무포털 | 설정 마법사, 인증서 점검, EVPN과 나이스 로그인을 돕습니다. | 본인 교육행정 인증서, 학교 밖에서는 EVPN 승인과 AXGATE |
| 11-나이스복무 | 본인 복무·출장·41조 연수 신청을 돕습니다. | 나이스 로그인, 저장된 개인결재선 이름 |
| 12-나이스출결 | 출결 캘린더·나이스 입력·월마감을 돕습니다. 출결 MCP는 별도로 등록합니다. | 나이스 로그인, 구글 캘린더를 쓸 때 OAuth 클라이언트 파일 |
| 13-에듀파인 | 지출품의·결재요청과 물품검수를 돕습니다. | 에듀파인 로그인과 통합설치, 한컴오피스 한글, 저장된 나의결재선 |
| 20-구글 | 구글 연결과 공문 포스터의 드라이브 업로드를 돕습니다. | 구글 계정과 사용할 기능의 OAuth 설정 |
| 21-한글 | 한글 MCP를 연결해 한글 문서를 읽고 `.hwpx` 양식을 채웁니다. | 한컴오피스 한글, uv |
| 30-메신저 | 쿨메신저·카카오톡으로 보낼 글의 초안을 준비합니다. | 해당 PC 앱, 본인 로그인 |
| 40-위젯 | 나이스·에듀파인 바로가기 위젯 설치를 돕습니다. AI 사용량 위젯은 사용량을 읽은 계정만 표시합니다. | 작업 폴더 |
| 50-코덱스 | 선택(있는 분만) · 안티그래비티에서 코덱스에 작업을 맡길 수 있게 합니다. | Node.js LTS, Codex CLI, ChatGPT 로그인 |
| 60-리모트 | 다른 기기에서 이 PC의 안티그래비티를 쓰도록 리모트를 관리합니다. | `agy`, 본인 구글 계정과 접속할 기기 |
| 70-깃허브 | 두 컴퓨터에서 작업을 이어 쓰고 수업 도구를 Pages로 배포할 수 있게 합니다. | Git, GitHub CLI(`gh`), 깃허브 계정 |

## 개인정보와 라이선스

기본 훅은 안티그래비티의 `run_command`로 요청한 일부 Git 명령을 검사합니다. 다른 터미널·도구나 모든 개인정보를 탐지하지는 못합니다. 공유 전 파일과 전송 범위를 직접 확인하세요.

학생 이름·번호·출결 사유, 학교 이름, 연락처, 인증서 이름, 비밀번호, 인증 토큰과 업무 캡처는 깃허브에 올리지 마세요. 화면과 보고에는 실제 값 대신 있음/없음이나 건수만 표시하세요.

원본 업무 코드는 MIT 라이선스입니다. 다시 나눌 때 상위 작업 폴더의 [LICENSE](LICENSE) 원본을 키트와 함께 두세요.

나이스·에듀파인 같은 정부 시스템의 자동화는 본인 인증서로 본인 업무에만 사용하고, 동료에게 나누기 전에 학교·교육청 지침을 확인하세요.

## 강사용 마켓플레이스 배포

`marketplace.json`은 주소와 해시가 자리표시인 동안 **등록용 아님(초안)**입니다. 강사가 ZIP 배포를 선택하면 각 `source.url`을 해당 ZIP의 HTTPS 다운로드 주소로, `source.sha256`을 그 ZIP의 SHA-256 값으로 바꾼 뒤 `agy plugin validate marketplace.json --strict`를 실행하세요. 수강생 설치는 키트의 `plugins/` 폴더에서 진행됩니다.

## 바로가기 위젯의 접속 모드

접속 방식의 기본값 **자동**은 랜선이면 바로 접속하고 와이파이면 EVPN을 연결합니다. 랜선이어도 업무포털이 열리지 않으면(집 랜선 등) EVPN을 연결합니다. 와이파이로 쓰려면 EVPN 준비를 마치고 위젯 설정 창에 EVPN 아이디를 넣어 두세요. 필요하면 **우클릭 → 접속 방식**에서 업무망이나 EVPN으로 고정할 수 있습니다. 별도 위젯을 설치할 필요가 없습니다.

위젯이 연결한 EVPN은 끊을 때까지 유지됩니다. 작업을 마치면 **우클릭 → EVPN 끊기**를 누르세요. **위젯 끄기**를 누르면 위젯이 새로 연결한 EVPN만 함께 끊습니다. 미리 열기와 키워드 자동 조회는 EVPN을 새로 연결하지 않습니다.

기본 업무 저장소를 새로 받을 때 설치 프로그램이 접속 모드를 적용합니다. 즉시 시작하는 작업은 [실행]을 눌러야 시작됩니다. 양식은 바로 열립니다. 기존 기본 배포본에는 실행 확인을 추가하고 직접 수정한 버전은 유지합니다. 위젯이 열려 있다면 껐다 켜 주세요.
