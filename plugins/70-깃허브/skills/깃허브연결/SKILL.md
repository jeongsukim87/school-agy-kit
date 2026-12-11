---
name: 깃허브연결
description: Git과 GitHub CLI(gh) 설치 및 로그인 상태를 확인하고, 선생님이 직접 깃허브에 로그인할 수 있게 안내한다. "깃허브 연결해 줘", "깃허브 로그인 확인해 줘", "gh 로그인해 줘" 라고 하면 실행.
---

# 깃허브연결 — Git·gh 준비와 본인 로그인

## 1. 설치 확인

```powershell
git --version
gh --version
```

- `git`이 없으면 [git-scm.com](https://git-scm.com/download/win)에서 설치하도록 안내한다(기본값 그대로 [Next]).
- `gh`가 없으면 선생님 확인 후 설치한다:
  ```powershell
  winget install --id GitHub.cli --source winget
  ```
  설치 뒤에는 터미널이나 안티그래비티를 껐다 켜서 `PATH`가 반영되게 한다.

## 2. 로그인 상태 확인

```powershell
gh auth status
```

- 결과에서 실제 계정명이나 토큰 값은 대화에 옮겨 적지 않고 «깃허브 로그인됨 / 로그인 필요»로만 보고한다.

## 3. 선생님 차례 — 직접 로그인

로그인이 되어 있지 않으면 **선생님이 터미널에서 직접** 아래 명령을 실행하도록 안내한다(로그인·브라우저 승인·인증 코드 입력은 대신하지 않는다):

```powershell
gh auth login
```

선택 순서 안내:
1. `GitHub.com` 선택
2. 프로토콜: `HTTPS` 선택
3. Git 자격 증명 인증: `Yes` 선택
4. 로그인 방법: `Login with a web browser` 선택 → 터미널에 뜬 일회용 코드를 복사해 브라우저에 붙여 넣고 승인

## 4. 커밋 이름표 확인 (이 폴더에만)

작업 폴더에 `git config user.name`이 비어 있으면, 실제 개인 이메일을 쓰지 말고 이 폴더에만 깃허브 노리플라이 주소를 쓰도록 안내한다:

```powershell
git config user.name "<본인-깃허브-아이디>"
git config user.email "<본인-깃허브-아이디>@users.noreply.github.com"
```

## 5. 연결 확인

다시 `gh auth status`를 돌려 로그인 상태를 확인하고 결과를 보고한다.

## 꼭 지킬 것

- 깃허브 토큰, 비밀번호, 개인 이메일, 실명, 연락처, 인증서 이름, 학교 이름은 화면·대화·저장소에 적지 않는다.
- 로그인과 권한 승인은 반드시 선생님이 직접 진행한다.
- 저장소 생성·삭제·공개 범위 변경은 대상과 영향을 미리 보여 주고 선생님이 «예»라고 답한 뒤에만 실행한다.
