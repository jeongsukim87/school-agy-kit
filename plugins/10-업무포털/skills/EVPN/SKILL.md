---
name: EVPN
description: "EVPN 상태를 점검하고 본인 계정과 도우미를 준비한다. «EVPN 상태 봐 줘», «EVPN 설정해 줘»라고 하면 실행한다."
---

# EVPN

랜선 업무망인지 EVPN을 쓰는지 먼저 확인한다. 서울에서 확인된 절차다. 다른 지역에서는 «아직 시험 안 된 지역»이라고 안내한다.

1. 작업 폴더에서 상태부터 확인한다. 이 명령으로 AXGATE 클라이언트, 도우미, 연결 상태를 본다. C 드라이브 전체 검색이나 `Win32_Product` 조회는 피한다.

```powershell
.\.venv\Scripts\python.exe -X utf8 evpn.py
```

2. AXGATE가 없으면 교육청 EVPN 포털의 [다운로드]에서 설치한다. 본인 계정과 도우미 설정이 필요하면 아래 순서로 진행한다. EVPN 아이디는 선생님이 터미널에서 자리표시자를 바꿔 입력한다. 도우미 설치 승인 창의 [예]는 선생님이 직접 누른다.

```powershell
.\.venv\Scripts\python.exe -X utf8 evpn.py setup --user "<EVPN 아이디>"
.\.venv\Scripts\python.exe -X utf8 evpn.py install
.\.venv\Scripts\python.exe -X utf8 evpn.py
```

EVPN 비밀번호가 인증서 비밀번호와 다르면 `.\.venv\Scripts\python.exe -X utf8 evpn.py password`로 별도 입력 창을 연다. 선생님이 그 창에 직접 입력한 뒤 상태를 다시 확인한다.

3. 처음에는 아래 연결 시험만 한다. 결과가 불명확하면 업무로 넘어가지 않는다.

```powershell
$check = & .\.venv\Scripts\python.exe -X utf8 run_vpn.py --minutes 2 -- python -X utf8 evpn.py ping 2>&1
```

4. EVPN에서는 연결부터 업무와 연결 정리까지 한 번에 실행한다. 일부 지역은 연결 중 일반 인터넷이 끊긴다. AXGATE 2차 인증과 «이미 접속» 창은 도우미가 처리한다.

```powershell
.\.venv\Scripts\python.exe -X utf8 run_vpn.py -- python -X utf8 evpn.py ping
.\.venv\Scripts\python.exe -X utf8 run_vpn.py --minutes 8 -- python -X utf8 edufine_inspect.py
```

맨 앞에는 가상환경 파이썬을 지정하고 `--` 뒤에는 `python`을 쓴다. 결과는 마지막 `RESULT_JSON`의 `connected`와 `work_exit` 등으로 확인한다. 실행 전부터 연결되어 있으면 기존 연결은 유지된다. 이번 실행에서 연결한 VPN이 끊기지 않으면 선생님께 바탕화면의 «VPN 끊기»를 두 번 누르도록 안내한다.

## 꼭 지킬 것

- 학생 이름·번호·출결 사유는 가리고 학생 자료는 건수로만 말한다. 연락처·인증서 이름·학교 이름·비밀번호는 화면이나 대화에 옮기지 않는다. 개인정보와 자격증명은 깃에 올리지 않는다.
- 보내기·상신·결재요청·지우기는 대상과 내용을 개인정보를 가려 먼저 보여 주고 선생님이 «예»라고 답한 뒤에만 실행한다.
- EVPN으로 나이스나 업무포털에 접근할 때는 작업 폴더의 `run_vpn.py`로 업무를 감싼다. 터미널 실행 제한은 10분으로 두고 `RESULT_JSON`에서 연결·작업 결과를 확인한다.

`connected=true`와 `work_exit=0`은 연결과 명령 종료만 뜻한다. 안쪽 업무 결과와 목록을 별도로 확인한다. `timeout` 또는 결과 누락이면 중복 실행하지 않는다. 새 연결은 `disconnected`와 `internet_after`도 확인하고 복구되지 않으면 AXGATE 상태와 인터넷 연결부터 점검한다. 연결 중 구글을 읽지 못하면 출결 처리를 중단하고 학교 업무망에서 다시 대조한다.
