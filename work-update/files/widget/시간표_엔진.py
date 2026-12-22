# -*- coding: utf-8 -*-
"""컴시간알리미 웹(comci.net)에서 선생님 한 분의 이번 주·다음 주 수업을 읽는다 (읽기만 한다).

  python widget\\시간표_엔진.py --school 학교코드 --teacher 선생님이름
  python widget\\시간표_엔진.py --search 학교이름
  → 마지막 줄 RESULT_JSON={...}

크롬 없이 파이썬만으로 읽는다 (exe 로 묶어 배포하려고 — 2026-11-11).
컴시간 웹 페이지(/st)는 자바스크립트를 겹겹이 감싸 두고(hour-obfuscated), 시간표 자료는 AES(enc5)로 잠가 둔다.
그래서 매번 페이지를 받아
  1) 감싼 스크립트를 풀고  2) 거기서 주소·접두어·AES 열쇠·글자 XOR 열쇠·자료 이름(자료166 같은 것)을 찾아
  3) 페이지가 하는 것과 똑같이 자료를 받아 푼다.
값을 코드에 박지 않고 페이지에서 찾으므로 컴시간이 숫자·이름을 바꿔도 따라간다.
감싸는 방식 자체가 바뀌면 «컴시간 페이지 모양이 바뀌었습니다» 로 끝난다 → 이 파일의 정규식을 고칠 것.
"""
import argparse
import base64
import json
import re
import sys
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar

BASE = "http://comci.net:4082/"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"

_OBF = re.compile(r"/\* hour-[a-z-]*obfuscated-v\d \*/\s*\(function\(a,k\)\{.*?\(0,eval\)\(s\);\}\)\((\[\[.*?\]\]),\s*(\d+)\);?", re.S)


class PageChanged(Exception):
    pass


def _deobf(arr, k):
    out = []
    for flag, b in arr:
        if flag:
            out.append(b)
            continue
        for j in range(0, len(b), 4):
            out.append(chr(int(b[j:j + 4], 16) ^ ((k + (j // 4) * 13) & 255)))
    return "".join(out)


def _need(pattern, text, what, flags=0):
    m = re.search(pattern, text, flags)
    if not m:
        raise PageChanged("컴시간 페이지 모양이 바뀌었습니다 (%s 못 찾음)" % what)
    return m


def _func(src, name):
    """function 이름(...){ ... } 의 본문 (중괄호 짝 맞춰서)."""
    i = src.find("function %s(" % name)
    if i < 0:
        raise PageChanged("컴시간 페이지 모양이 바뀌었습니다 (함수 %s 못 찾음)" % name)
    j = src.index("{", i)
    depth = 0
    for k in range(j, len(src)):
        if src[k] == "{":
            depth += 1
        elif src[k] == "}":
            depth -= 1
            if depth == 0:
                return src[i:k + 1]
    return src[i:]


class Comci:
    def __init__(self, timeout=20):
        self.timeout = timeout
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
        html = self._get(BASE + "st").decode("euc-kr", "replace")
        self.token = _need(r"__HourRequestToken\s*=\s*'([^']*)'", html, "접속 토큰").group(1)
        src = html
        for _ in range(6):
            new = _OBF.sub(lambda m: "\n" + _deobf(json.loads(m.group(1)), int(m.group(2))) + "\n", src)
            if new == src:
                break
            src = new
        self.src = src
        # 2026-11-25: 컴시간이 함수·자료 이름을 전부 무작위로 바꿨다 → 이름이 아니라 «모양»으로 찾는다
        # (오후에는 GET 주소 → POST 본문 방식으로도 바뀜. 둘 다 읽는다)
        self.post = False
        m = re.search(r"url:'\./(\d+)',[^}]*?data:btoa\(s8\+'_'\+r\+'([^']*)'\)", src, re.S)
        if m:
            self.post = True
        else:
            m = _need(r"url:'\./(\d+)\?'\+btoa\(s7\+'_'\+da1\+'_'\+r\+'([^']*)'\)", src, "시간표 주소")
        self.route, self.tt_suffix = m.group(1), m.group(2)
        m = re.search(r"var s7='([^']*)'\+encodeURIComponent\(sc\);\s*return \$\.ajax\(\{\s*url:'\./(\d+)'.*?data:encodeURIComponent\(btoa\(s7\+'([^']*)'\)\)", src, re.S)
        if m:
            self.sc_prefix, self.sc_route, self.sc_suffix = m.group(1), m.group(2), m.group(3)
        else:
            m = _need(r"url:'\./(\d+)\?'\+(?:encodeURIComponent\()?btoa\('([^']*)'\+encodeURIComponent\(sc\)\+'([^']*)'\)", src, "학교찾기 주소")
            self.sc_route, self.sc_prefix, self.sc_suffix = m.group(1), m.group(2), m.group(3)
        self.data_prefix = _need(r"\w+\('([^']+)',\s*storage\.sc\s*,\s*r\s*,\s*'[01]'\)", src, "시간표 접두어").group(1)
        m = _need(r"\(function\(a\)\{return (a\[\d\](?:\+a\[\d\])*);?\}\)\(\[([^\]]+)\]\)", src, "AES 열쇠")
        parts = re.findall(r"'([0-9a-fA-F]+)'", m.group(2))
        self.aes_key = bytes.fromhex("".join(parts[int(i)] for i in re.findall(r"a\[(\d)\]", m.group(1))))
        self.xor = bytes(int(x) for x in _need(r"String\.fromCharCode\(((?:\d+\s*,\s*){4,}\d+)\)", src, "글자 열쇠").group(1).split(","))
        # 학급 시간표를 그리는 함수에서 자료 이름을 찾는다
        tbl = next((m.group(0) for m in re.finditer(r"function [^(\s]+\(자료,학년,반\)\s*\{", src)
                    if " 반 시간표" in _func(src, m.group(0)[9:m.group(0).index("(")])), None)
        if not tbl:
            raise PageChanged("컴시간 페이지 모양이 바뀌었습니다 (학급 시간표 함수 못 찾음)")
        body = _func(src, tbl[9:tbl.index("(")])
        # 11/28: 지역 변수 이름(원자료·일일자료)도 무작위로 바뀜 → «이름=함수(자료.X[학년][반]…)» 두 줄의 순서로 찾는다 (앞=원자료, 뒤=일일자료)
        cells = re.findall(r"\w+=\w+\(자료\.([^\[]+)\[학년\]\[반\]\[요일\]\[교시\]\)", body)
        if len(cells) < 2:
            raise PageChanged("컴시간 페이지 모양이 바뀌었습니다 (원자료 못 찾음)")
        self.K = {
            "orig": cells[0], "daily": cells[1],
            "name": _need(r"\w+\(자료\.([^\[]+)\[th\]", body, "성명 자료").group(1),
            "subj": _need(r"\w+\(자료\.([^\[]+)\[sb\]", body, "과목 자료").group(1),
            "start": _need(r"new Date\(\w+\(자료\.([^)]+)\)\)", body, "시작일").group(1),
            "times": _need(r"자료\.([^\[\s]+)\[교시-1\]", body, "일과시간").group(1),
            "days": _need(r"일자설정하기\(\w+\.([^,\s]+),", src, "일자 목록").group(1),
        }
        # 12/03: 나눌 수를 식 안에 바로 쓰지 않고 «var k=6760;» 처럼 변수에 먼저 담게 바뀜 → 둘 다 읽는다
        m = re.search(r"Math\.floor\([\w.]+\[i\]\[0\]/(\d+)\)\+(\d+)", src)
        if m:
            self.sc_div, self.sc_add = int(m.group(1)), int(m.group(2))
        else:
            m = _need(r"var (\w+)=(\d+);\s*var \w+=Math\.floor\([\w.]+\[i\]\[0\]/\1\)\+(\d+)", src, "학교코드 위치")
            self.sc_div, self.sc_add = int(m.group(2)), int(m.group(3))

    def _get(self, url, token=None, data=None):
        req = urllib.request.Request(url, data=data.encode() if data is not None else None,
                                     headers={"User-Agent": UA, "Referer": BASE + "st"})
        if data is not None:
            req.add_header("Content-Type", "text/plain; charset=UTF-8")
        if token is not None:
            req.add_header("X-Hour-Token", token)
            req.add_header("X-Requested-With", "XMLHttpRequest")
        try:
            with self.op.open(req, timeout=self.timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            body = e.read()[:60].decode("utf-8", "replace")
            raise RuntimeError("컴시간 서버 응답 %d %s" % (e.code, body))

    # ── 페이지 함수 따라 하기 ──
    def hchange(self, data):
        from cryptography.hazmat.primitives import padding
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        data = data.rstrip("\x00")
        if not re.match(r"(enc\d|\d+):", data):
            return data
        p = data.split(":")
        if len(p) != 4:
            raise RuntimeError("시간표 자료가 이상합니다")
        dec = bytes.fromhex if p[0] == "enc1" else (lambda s: base64.b64decode(s))
        iv, ct = dec(p[1]), dec(p[2])
        d = Cipher(algorithms.AES(self.aes_key), modes.CBC(iv)).decryptor()
        raw = d.update(ct) + d.finalize()
        u = padding.PKCS7(128).unpadder()
        return (u.update(raw) + u.finalize()).decode("utf-8").rstrip("\x00")

    def qn(self, s):
        if not s:
            return ""
        b = base64.b64decode(s)
        return bytes(c ^ self.xor[i % len(self.xor)] for i, c in enumerate(b)).decode("euc-kr", "replace")

    def name(self, s):
        try:
            n = self.qn(s)
        except Exception:
            return ""
        if ("*" in n and not n.startswith("*") and not n.endswith("*")) or (len(n) == 2 and n[1] == "*"):
            return n
        return n.replace("*", "", 1)

    def timetable(self, school, r=1):
        q = base64.b64encode(("%s%s_0_%s%s" % (self.data_prefix, school, r, self.tt_suffix)).encode()).decode()
        if self.post:
            raw = self._get(BASE + self.route, self.token, data=q)
        else:
            raw = self._get(BASE + self.route + "?" + q, self.token)
        d = self.hchange(raw.decode("utf-8", "replace"))
        j = d[:d.rfind("}") + 1]
        return json.loads(j) if len(j) > 2 else None

    def search(self, name):
        inner = self.sc_prefix + urllib.parse.quote(name, safe="-_.!~*'()") + self.sc_suffix
        q = urllib.parse.quote(base64.b64encode(inner.encode()).decode(), safe="-_.!~*'()")
        if self.post:
            raw = self._get(BASE + self.sc_route, self.token, data=q)
        else:
            raw = self._get(BASE + self.sc_route + "?" + q, self.token)
        d = json.loads(self.hchange(raw.decode("utf-8", "replace")))
        out = []
        for row in d.get("학교검색") or []:
            if not row or row[0] == 0:
                continue
            try:
                code = self.qn(row[row[0] // self.sc_div + self.sc_add])
                out.append({"region": self.qn(row[1]), "name": self.qn(row[2]), "code": str(int(code))})
            except Exception:
                continue
        return out


def _split(v):
    """splitData — 오른쪽부터 세 자리씩 → [교사, 과목, 묶음]."""
    s = str(v)
    parts = []
    while s:
        parts.append(int(s[-3:]))
        s = s[:-3]
    return parts or [0]


def _ba(daily, orig, alert):
    """baSplit — (교사번호, 과목번호, 바뀜?)."""
    sd = str(daily)
    if str(alert) == "1":
        if sd.startswith(">"):
            m, chg = _split(sd[1:]), True
        else:
            m, chg = _split(sd), False
    else:
        m, chg = _split(sd), str(orig) != sd
    th = m[0]
    sb = (m[1] if len(m) > 1 else 0) + (m[2] if len(m) > 2 else 0) * 1000
    return th, sb, chg


def _cell(H, key, g, c, d, p):
    try:
        v = H[key][g][c][d][p]
        return 0 if v is None else v
    except (IndexError, KeyError, TypeError):
        return 0


def fetch(school, teacher, weeks=2):
    cc = Comci()
    first = cc.timetable(school, 1)
    if not first:
        raise RuntimeError("학교코드 %s 의 시간표가 없습니다" % school)
    K = cc.K
    names = [cc.name(v) for v in first[K["name"]]]
    th_me = next((i for i, n in enumerate(names) if i > 0 and n == teacher), 0)
    out = {"school": cc.qn(first.get("학교명")), "region": cc.qn(first.get("지역명")),
           "teachers": [n for n in names[1:] if n], "times": first.get(K["times"]) or [],
           "found": th_me > 0, "weeks": []}
    if not th_me:
        return out
    today_r = first.get("오늘r") or 1
    rs = [x[0] for x in first.get(K["days"]) or [] if x[0] >= today_r][:weeks] or [1]
    for r in rs:
        H = first if r == 1 else cc.timetable(school, r)
        if not H:
            continue
        sep = H.get("분리", 100)
        lessons, per_day = [], {}
        for g in range(1, len(H["학급수"])):
            for c in range(1, H["학급수"][g] + 1):
                for d in range(1, 6):
                    try:
                        per_day[d] = max(per_day.get(d, 0), H["요일별시수"][g][d] or 0)
                    except (IndexError, TypeError):
                        pass
                    for p in range(1, 9):
                        o, n = _cell(H, K["orig"], g, c, d, p), _cell(H, K["daily"], g, c, d, p)
                        th, sb, chg = _ba(n, o, H.get("변경알림"))
                        wth, wsb, _ = _ba(str(o).lstrip(">"), o, 0)
                        subj = lambda s: cc.qn(H[K["subj"]][s % sep]) if s % sep < len(H[K["subj"]]) else ""
                        if th == th_me:
                            lessons.append({"d": d, "p": p, "g": g, "c": c, "subj": subj(sb), "changed": chg})
                        elif wth == th_me:
                            lessons.append({"d": d, "p": p, "g": g, "c": c, "subj": subj(wsb), "removed": True})
        start = cc.qn(H.get(K["start"]))
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", start) or not out["times"]:
            raise PageChanged("컴시간 페이지 모양이 바뀌었습니다 (시작일·일과시간을 못 읽음)")
        out["weeks"].append({"r": r, "start": start, "limit": H.get("열람제한일") or "",
                             "perDay": {str(k): v for k, v in per_day.items()}, "lessons": lessons})
    return out


def search(name):
    return Comci().search(name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--school", default="")
    ap.add_argument("--teacher", default="")
    ap.add_argument("--weeks", type=int, default=2)
    ap.add_argument("--search", default="", help="학교 이름으로 학교코드 찾기")
    a = ap.parse_args()
    try:
        if a.search:
            res = {"ok": True, "schools": search(a.search.strip())}
        else:
            res = {"ok": True, **fetch(a.school, a.teacher.strip(), a.weeks)}
    except Exception as e:
        res = {"ok": False, "error": (str(e).splitlines() or [type(e).__name__])[0][:200]}
    sys.stdout.write("RESULT_JSON=" + json.dumps(res, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
