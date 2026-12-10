const ZONE = 'America/Chicago';

let zoneFmt = null;

function zoneOffsetMs(date) {
  zoneFmt ||= new Intl.DateTimeFormat('en-US', { timeZone: ZONE, hourCycle: 'h23', year: 'numeric', month: 'numeric', day: 'numeric', hour: 'numeric', minute: 'numeric', second: 'numeric' });
  const parts = zoneFmt
    .formatToParts(date).reduce((o, p) => ({ ...o, [p.type]: Number(p.value) }), {});
  return Date.UTC(parts.year, parts.month - 1, parts.day, parts.hour, parts.minute, parts.second) - date.getTime();
}

export function nextSevenPm(now = new Date()) {
  const local = new Date(now.getTime() + zoneOffsetMs(now));
  let target = Date.UTC(local.getUTCFullYear(), local.getUTCMonth(), local.getUTCDate(), 19) - zoneOffsetMs(now);
  if (target <= now.getTime()) target += 86400000;
  return new Date(target).toISOString();
}

export function lockTime(iso) {
  if (!iso) return '7 PM';
  return new Date(iso).toLocaleTimeString('en-US', { timeZone: ZONE, hour: 'numeric', minute: '2-digit' }).replace(':00', '');
}

export function untilText(iso) {
  const left = new Date(iso).getTime() - Date.now();
  if (!(left > 0)) return 'Any minute now';
  const total = Math.floor(left / 60000);
  const h = Math.floor(total / 60);
  const m = total % 60;
  return h ? h + 'h ' + String(m).padStart(2, '0') + 'm' : m + 'm';
}
