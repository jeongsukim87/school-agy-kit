// 키트가 넣는 공통 코드입니다. 앱마다 다른 기능은 App.gs 에 씁니다.
// 이름이 밑줄(_)로 끝나지 않는 함수는 누구나 부를 수 있습니다.
function doGet(e) {
  var p = (e && e.parameter) || {};
  if (p.check === '1') {
    var ok = false;
    try { ok = !!SpreadsheetApp.getActiveSpreadsheet().getSheets().length; } catch (err) {}
    return ContentService.createTextOutput(JSON.stringify({ kit: 'school-webapp', sheet: ok }))
      .setMimeType(ContentService.MimeType.JSON);
  }
  return HtmlService.createHtmlOutputFromFile(p.page === 'admin' ? 'Admin' : 'Index')
    .setTitle(APP_TITLE)
    .addMetaTag('viewport', 'width=device-width, initial-scale=1');
}

// 기록 한 줄 남기기. 첫 줄이 비어 있으면 header 를 먼저 씁니다.
function saveRow_(header, row) {
  var lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    var sheet = SpreadsheetApp.getActiveSpreadsheet().getSheets()[0];
    if (sheet.getLastRow() === 0) sheet.appendRow(header);
    sheet.appendRow(row.map(function (v) {
      var s = v instanceof Date || typeof v === 'number' ? v : String(v === undefined || v === null ? '' : v).slice(0, 500);
      return typeof s === 'string' && /^[=+\-@]/.test(s) ? "'" + s : s;  // 수식으로 바뀌지 않게
    }));
    SpreadsheetApp.flush();
  } finally { lock.releaseLock(); }
}

function hash_(text) {
  return Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, text, Utilities.Charset.UTF_8)
    .map(function (b) { return ('0' + (b & 255).toString(16)).slice(-2); }).join('');
}

// 교사 화면 로그인. 맞으면 6시간 쓰는 임시 표를 돌려줍니다.
function adminLogin(password) {
  if (!ADMIN_HASH || !password || hash_(ADMIN_SALT + String(password)) !== ADMIN_HASH) {
    Utilities.sleep(1000);
    return '';
  }
  var ticket = Utilities.getUuid();
  CacheService.getScriptCache().put('ticket_' + ticket, '1', 21600);
  return ticket;
}

// 교사만 쓰는 함수는 첫 줄에서 반드시 requireAdmin_(ticket) 을 부릅니다.
function requireAdmin_(ticket) {
  if (!ticket || CacheService.getScriptCache().get('ticket_' + ticket) !== '1') throw new Error('교사 로그인이 필요합니다.');
}
