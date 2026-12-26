---
name: 코덱스
description: 선택(있는 분만) · 코덱스 연결 또는 밑작업을 명시적으로 요청한 경우에만 사용한다.
---

# 코덱스 — 안티그래비티가 중심이 되어 외주 맡기기

**선택(있는 분만)** · 아래 절차는 구독자가 코덱스를 명시적으로 요청할 때만 따른다. 그 외에는 한도나 설치·로그인을 확인하지 말고 안티그래비티가 직접 실행하고 결과를 확인한다. 연결되지 않았거나 한도가 없으면 안티그래비티가 작업을 나눠 직접 마친다. 설치·로그인 안내는 연결을 요청한 경우에만 한다. MCP·구글을 비롯한 모든 연결과 실제 업무 시스템 조작은 항상 안티그래비티가 직접 한다. 외부 전달이 허용된 비개인 자료의 밑작업·검토만 맡기고 저장·상신·결재는 미리 보기 뒤 선생님의 별도 «예»를 한 건씩 받는다.

**중심은 안티그래비티다.** 일을 나누고 지시하고, 코덱스가 돌려준 최종 결과 파일을 검증해 선생님께 보고하는 역할은 안티그래비티가 맡는다. 중간 로그는 버리고 최종 결과 파일만 읽어 한도를 아낀다.

## 1. 준비 확인 (그 컴퓨터에서 처음 한 번)

1. 설치와 로그인 상태를 확인한다:
   ```powershell
   codex --version
   codex login status
   ```
2. `codex`를 못 찾으면 Node.js(`node --version`, `npm.cmd --version`)를 확인한다.
   - Node.js가 없으면 [nodejs.org](https://nodejs.org)에서 LTS 버전을 설치하도록 안내한다.
   - npm이 있으면 선생님 확인 후 전역 설치를 진행한다:
     ```powershell
     npm.cmd install -g @openai/codex
     ```
3. `Logged in using ChatGPT`가 아니면 **선생님 차례**로 안내한다. 선생님이 터미널에서 직접 로그인한다(로그인은 대신하지 않는다):
   ```powershell
   codex login
   ```
   로그인을 마치면 `codex login status`로 성공 여부를 확인한다.

## 2. 코덱스에 맡기기 (Windows PowerShell 기준)

- **지시는 반드시 표준 입력(stdin, 파이프)으로 넘기고 `-`로 받는다.** Windows PowerShell 5.1은 인자 안의 큰따옴표를 지워 여러 줄 지시가 깨질 수 있다.
- 파이프 전에 `$OutputEncoding`을 UTF-8로 맞춘다.
- **기본은 읽기 전용(`-s read-only --ephemeral`)**으로 실행한다.
- 결과 파일은 저장소 밖(`$env:TEMP` 또는 스크래치패드)에 두고, 중간 출력은 버린 뒤 `-o` 결과 파일만 읽는다.
- 실행 도구 시간 제한은 10분(600000ms)으로 넉넉히 준다.

```powershell
$OutputEncoding = [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$prompt = @'
<한국어 지시: 대상 파일, 할 일, 짧은 출력 형식(예: 10줄 이내)>
'@
$outFile = Join-Path $env:TEMP ([guid]::NewGuid().ToString('N') + '.txt')
$prompt | codex exec -s read-only --ephemeral -C "<작업 폴더>" -o $outFile - *> $null
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $outFile -PathType Leaf)) { throw '결과를 받지 못했습니다.' }
$answer = Get-Content -LiteralPath $outFile -Encoding UTF8 -Raw
if ([string]::IsNullOrWhiteSpace($answer)) { throw '빈 결과입니다.' }
```

- 작업 폴더가 깃 저장소가 아니면(빈 연습 폴더 포함) `--skip-git-repo-check`를 꼭 붙인다. 없으면 결과 파일 없이 끝난다.
- 웹 검색이 필요하면 `codex --search exec ...`처럼 `--search`를 `exec` 앞에 둔다.
- **파일 수정이 꼭 필요할 때만** 선생님께 먼저 확인한 뒤 `-s workspace-write`를 쓴다. 지시문에 «지정한 파일만 수정할 것, 커밋·푸시 금지»를 반드시 적는다.
- **금지 옵션**: `--dangerously-bypass-approvals-and-sandbox`를 비롯한 모든 `dangerously` 플래그는 절대 쓰지 않는다.
- 모델은 `~/.codex/config.toml` 기본 설정을 따르며, 선생님이 지정한 경우에만 `-m <모델>` 옵션을 붙인다.

## 3. 확인하고 보고

1. 코덱스가 만든 결과 파일을 그대로 믿지 말고, 핵심 근거 한두 곳은 안티그래비티가 직접 파일을 열어 맞는지 확인한다.
2. 파일을 고친 경우에는 `git diff --stat`과 필요한 `git diff <파일>`을 직접 검토해 의도와 맞는지 본다.
3. 선생님께는 **«코덱스가 한 일 / 안티그래비티가 확인한 것 / 확인 못 한 것»**으로 나누어 보고한다.

## 4. 절대 넘기지 않는 것

- 학생 이름·번호·출결 자료, `teacher_config.json`, `oauth_client.json`, 토큰·열쇠 파일
- 나이스·에듀파인 실제 조작(로그인·입력·상신·결재요청)
- 깃 커밋·푸시·외부 전송

## 꼭 지킬 것

- 학생 자료·설정·열쇠 파일·나이스/에듀파인 실제 조작은 코덱스에 절대 넘기지 않는다.
- 학생 정보는 건수로만 보고하고, 연락처·이메일·인증서 이름·학교 이름은 화면·대화·저장소에 적지 않는다.
- `dangerously` 플래그는 절대 사용하지 않으며, 파일 수정·삭제·전송은 바뀔 내용을 미리 보여 주고 선생님이 «예»라고 답한 뒤에만 실행한다.
- 결과 파일과 임시 파일은 저장소 밖(`$env:TEMP`)에만 두고 깃에 올리지 않는다.

PowerShell이 npm의 스크립트 실행을 막으면 `codex.cmd` 존재를 확인하고 해당 명령을 쓴다. 업무 폴더 전체를 넘기지 않는다. 승인한 공개 자료만 담은 별도 폴더를 작업 위치로 지정한다. 결과 누락·빈 파일·실패 시 이전 결과를 사용하지 않는다.
