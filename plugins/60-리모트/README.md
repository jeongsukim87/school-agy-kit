# 리모트

본인 전용 학교 컴퓨터나 집 컴퓨터에 리모트 컨트롤을 켜고, 휴대폰 «Google Antigravity» 앱에서 같은 구글 계정으로 연결해 작업하는 플러그인입니다.

플러그인을 부르려면 `/기능 리모트`를 입력합니다. «리모트 켜 줘», «리모트 상태 봐 줘», «리모트 꺼 줘»라고 말해도 됩니다.

## 켜기

안티그래비티 CLI(`agy`)가 설치된 본인 전용 Windows 컴퓨터와 구글 계정(AI Pro 로그인)이 필요합니다. 아래 명령의 `학교PC`에는 개인정보가 들어가지 않은 기기 별명을 넣습니다.

```powershell
& "$env:USERPROFILE\.gemini\bin\agy.exe" remote-control start --session --name "학교PC"
```

연수 기본값인 `--session`을 쓰면 로그아웃할 때 리모트가 멈춥니다. 컴퓨터를 켤 때마다 자동으로 시작하게 하려면 `--session`을 빼고 **관리자 권한 PowerShell**에서 실행합니다. `Access is denied`가 뜨면 관리자 권한이 없는 것입니다. 앱의 컴퓨터 목록에서 실제로 켜졌는지 확인하세요.

## 폰에서 연결하기

1. 휴대폰에 공식 앱 **Google Antigravity**를 설치합니다: [안드로이드](https://play.google.com/store/apps/details?id=com.google.android.apps.antigravity) · [아이폰](https://apps.apple.com/app/google-antigravity/id6825611661). 안드로이드 14, iOS 26 이상이 필요합니다. 이름이 비슷한 다른 회사 앱을 받지 않도록 이 주소를 씁니다.
2. 학교 컴퓨터와 **같은 구글 계정**으로 로그인합니다. 맨 위 **All devices**를 눌러 컴퓨터를 고릅니다. 없으면 **Connect a Computer… → Scan QR code**로 컴퓨터 안티 **Settings → Environments**의 QR 코드를 찍습니다.
3. 목록의 **Remote**는 구글 클라우드입니다. 학교 컴퓨터에서 일하려면 반드시 **컴퓨터 이름**을 고릅니다.
4. 폰에서 `/점검`을 보내면 학교 컴퓨터에서 실행되고 약 1분 뒤 폰에 결과 표가 옵니다.

앱을 설치할 수 없는 휴대폰은 인터넷에서 [안티그래비티 웹](https://antigravity.google.com)에 로그인해 같은 일을 할 수 있습니다.

## 안전하게 사용하고 끄기

폰에서 보낸 말도 학교 컴퓨터에서 그대로 실행됩니다. Turbo 권한이면 묻지 않고 실행합니다. 공용 PC나 남의 컴퓨터에서는 켜지 않습니다. 개인정보 규칙을 지키고 훅 적용 여부는 별도로 확인하세요(실측 후 확정).

연수가 끝나면 다음 명령으로 리모트 등록과 시작프로그램 항목까지 해제합니다.

```powershell
& "$env:USERPROFILE\.gemini\bin\agy.exe" remote-control stop
```

종료 후 `remote-control status`와 앱의 컴퓨터 목록을 함께 확인하세요. 표시가 다르면 종료 여부를 단정하지 말고 해당 PC에서 확인하세요.
