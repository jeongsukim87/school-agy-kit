// 앱마다 다른 기능을 씁니다. 아래는 그대로도 동작하는 예시입니다.
function submitRecord(data) {
  var number = String(data.number || '').trim(), nickname = String(data.nickname || '').trim();
  if (!/^\d{1,3}$/.test(number) || !nickname || nickname.length > 20) throw new Error('번호와 별명을 확인해 주세요.');
  if (CacheService.getScriptCache().get('closed') === '1') throw new Error('지금은 제출할 수 없습니다.');
  saveRow_(['시각', '번호', '별명', '내용'], [new Date(), Number(number), nickname, data.answer]);
  return '제출했습니다.';
}

function setOpen(ticket, open) {
  requireAdmin_(ticket);
  if (open) CacheService.getScriptCache().remove('closed');
  else CacheService.getScriptCache().put('closed', '1', 21600);
  return open ? '제출을 받는 중입니다.' : '제출을 닫았습니다.';
}
