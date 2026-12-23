---
name: 리모트
description: "agy remote-control 명령으로 리모트 컨트롤을 켜고 상태를 확인하고 끈다. «리모트 켜 줘», «리모트 상태 보여 줘», «리모트 꺼 줘», «폰에서 연결할 수 있게 해 줘» 라고 하면 실행."
---

# 리모트 — 휴대폰 앱에서 내 컴퓨터의 안티그래비티 쓰기

## 1. 안전 수칙과 켜기 전 상태 확인

1. **본인 전용 컴퓨터에서만 켠다.** 공용 PC나 남의 컴퓨터에서는 켜지 않는다.
2. 폰에서 보낸 말도 학교 컴퓨터에서 그대로 실행된다. Turbo 권한이면 묻지 않고 실행한다. 리모트에서도 개인정보 규칙을 지키고 훅 적용 여부는 따로 확인한다(실측 후 확정).
3. 기기 이름은 «학교PC»나 «집PC» 같은 별명을 쓴다. 아래 명령의 `학교PC`을 별명으로 바꾼다.
4. 켜기 전에 다음 명령으로 등록 상태를 확인한다.

   ```powershell
   & "$env:USERPROFILE\.gemini\bin\agy.exe" remote-control status
   ```

   실제로 켜져 있어도 `not registered`가 나올 수 있다. 연결 여부는 3절의 앱 컴퓨터 목록에 기기 이름이 보이는지로 판단한다. 상태를 보고할 때 이메일이나 계정 정보는 옮겨 적지 않는다.

## 2. 리모트 켜기

1. 사용할 별명을 보여 주고 «켜면 폰에서 이 컴퓨터를 조종할 수 있다. 끝나면 끄겠다»고 알린다. 선생님이 **«예»**라고 답하면 실행한다.

   ```powershell
   & "$env:USERPROFILE\.gemini\bin\agy.exe" remote-control start --session --name "학교PC"
   ```

2. `--session`은 연수 기본값이다. 로그아웃하면 리모트가 멈춘다. 컴퓨터를 켤 때마다 자동으로 시작하게 하려면 `--session`을 빼고 **관리자 권한 PowerShell**에서 실행한다.
3. `Access is denied`가 뜨면 관리자 권한이 없는 것이다. 성공으로 단정하지 말고 앱의 컴퓨터 목록에서 확인한다.
4. 앱에서 QR 코드로 연결할 때는 컴퓨터 안티의 **Settings → Environments → Enable Remote Control**을 켜면 «Device name» 옆에 QR 코드가 나온다. QR 코드와 연결 링크는 비밀번호처럼 다루고 캡처하거나 대화에 붙이지 않는다.

## 3. 폰에서 연결 확인하고 시험하기

1. 휴대폰에 공식 앱 **Google Antigravity**를 설치하게 안내한다: [안드로이드](https://play.google.com/store/apps/details?id=com.google.android.apps.antigravity) · [아이폰](https://apps.apple.com/app/google-antigravity/id6825611661). 안드로이드 14, iOS 26 이상이 필요하다. 이름이 비슷한 다른 회사 앱을 받지 않도록 이 주소를 쓴다.
2. 학교 컴퓨터와 **같은 구글 계정**으로 로그인한다. 맨 위 **All devices**를 눌러 컴퓨터를 고른다. 없으면 **Connect a Computer… → Scan QR code**로 컴퓨터 안티 **Settings → Environments**의 QR 코드를 찍는다.
3. 목록의 **Remote**는 구글 클라우드다. 학교 컴퓨터에서 일하려면 반드시 **컴퓨터 이름**을 고른다.
4. 폰에서 `/점검`을 보내면 학교 컴퓨터에서 실행되고 약 1분 뒤 폰에 결과 표가 온다.
5. 앱의 **Settings → Connected machines → Require authentication**(연결 전 화면 잠금 확인)은 켜 둔다. 앱을 설치할 수 없는 휴대폰은 [안티그래비티 웹](https://antigravity.google.com)을 쓴다.
6. 자리를 비울 때는 Windows 화면 잠금(`Win+L`)을 안내한다.

## 4. 연수 뒤 리모트 끄기

사용을 마치면 리모트 끄기를 제안한다. 끌 컴퓨터와 실행할 명령을 보여 주고 선생님이 **«예»**라고 답하면 실행한다.

```powershell
& "$env:USERPROFILE\.gemini\bin\agy.exe" remote-control stop
```

이 명령은 리모트 등록과 시작프로그램 항목까지 해제한다.

## 꼭 지킬 것

- 본인 전용 컴퓨터에서만 켜고, 공용 PC에서는 사용하지 않는다.
- 실명, 이메일, 연락처, 인증서 이름, 학교 이름은 기기 별명이나 화면·저장소에 적지 않는다. 학생 자료는 건수로만 보고한다.
- 리모트 켜기·끄기 및 원격에서 보내기·상신·결재요청·삭제 작업을 할 때는 대상과 내용을 미리 보여 주고 선생님이 «예»라고 답한 뒤에만 실행한다.

종료 후 `remote-control status`와 앱의 컴퓨터 목록을 함께 확인하세요. 표시가 다르면 종료 여부를 단정하지 말고 해당 PC에서 확인하세요.
