---
name: 한글연결
description: 한글(HWP) MCP 연결 상태를 확인하고 준비·시험 순서를 안내한다. "한글 연결해 줘", "한글 MCP 확인해 줘", "한글 문서 연결해 줘" 라고 하면 실행.
---

# 한글연결 — 한글(HWP) MCP 연결과 확인

한글 MCP 서버는 `hwp-mcp`다. 연결하면 한글 문서를 읽고 `.hwpx` 양식을 채울 수 있다.

## 1. 환경 확인

1. Windows PC인지 확인한다.
2. 한컴오피스 한글 프로그램이 설치되어 있는지 확인한다.
3. 현재 안티그래비티에 연결된 MCP 목록을 확인한다:
   ```powershell
   agy mcp list
   ```
   (`agy`가 `PATH`에 없으면 `& "$env:USERPROFILE\.gemini\bin\agy.exe" mcp list`로 실행한다.)

## 2. 한글 MCP 서버 연결

목록에 `hwp`가 이미 있으면 다시 등록하지 않는다. 없으면 `agy.exe`와 `uvx.exe`의 전체 경로를 확인한 뒤 한 번만 등록한다. 학교망에서 보안 인증서 오류로 막히지 않게 아래 `UV_` 설정을 빼지 않는다. `uvx`가 없으면 `winget install -e --id astral-sh.uv --source winget`으로 설치하고 `$env:LOCALAPPDATA\Microsoft\WinGet\Links\uvx.exe`에서 찾는다.

```powershell
$argsList = @('mcp','add','-e','UV_NATIVE_TLS=1','-e','UV_TLS_CA_STORE=system','hwp','--',$uvxPath,'--with','mcp==1.29.0','hwp-mcp'); & $agyPath @argsList
$env:UV_NATIVE_TLS='1'; $env:UV_TLS_CA_STORE='system'; & $uvxPath --with mcp==1.29.0 --from hwp-mcp python -c "print('ok')"
```

`ok`가 나오면 안티그래비티를 완전히 껐다 켜고(작업표시줄 ^ → 안티 아이콘 오른쪽 클릭 → Quit) `agy mcp list`에서 확인한다.

## 3. 읽기와 고치기

- 처음에는 개인정보가 없는 연습용 문서로 **읽기만** 시험한다(`read_hwp`, `read_hwp_text`, `read_hwp_tables`).
- **`.hwp`는 읽기만 한다.** 채우기·바꾸기를 하면 파일이 깨질 수 있다. 고치려면 한글에서 `.hwpx`로 다른 이름 저장한 새 파일을 쓴다(`fill_hwp_template`, `replace_hwp_text`, `create_hwpx_document`).
- 근태 색인 목록은 «월마감» 스킬의 `geuntae.py`로만 고친다.

## 꼭 지킬 것

- 학생 이름·번호·출결 사유·연락처·학교 이름이 들어 있는 `.hwp` 파일은 저장소 밖에 두고 깃에 올리지 않는다.
- 문서 안의 학생 자료를 보고할 때는 실명을 나열하지 않고 건수로만 안내한다.
- 한글 파일의 덮어쓰기·바꾸기·삭제 작업은 바뀔 내용과 백업 위치를 미리 보여 주고 선생님이 «예»라고 답한 뒤에만 실행한다.
