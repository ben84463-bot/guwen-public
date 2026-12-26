"""股紋公開版：每天把政府開放資料的收盤行情存進自己的專案（只用 Python 標準函式庫）。
來源：證交所、櫃買中心開放資料介面（政府資料開放授權條款第 1 版）。介面只給最新一天，漏抓的日子
改讀 GitHub 公開專案 mikru1688/twdaytrade-data 保存的同一份原始檔。不含任何券商分點資料。
另存公司內部人的持股餘額與轉讓申報（daily/insider.json），只留身分與股數，不留姓名。
用法：python3 daily.py ／ python3 daily.py --check
"""
import csv, datetime, gzip, io, json, os, sys, time, urllib.error, urllib.request
TWSE = 'https://openapi.twse.com.tw/v1/exchangeReport/'; TPEX = 'https://www.tpex.org.tw/openapi/v1/'
OLD = 'https://raw.githubusercontent.com/mikru1688/twdaytrade-data/HEAD/data/raw/'
FIRST = '2026-12-25'   # data.bin 已收到 2026-12-24
DIR = 'daily'; WARN = []

def js(url):
    """讀不到回傳空清單，不讓單一來源拖垮整次執行。"""
    for k in range(3):
        try:
            q = urllib.request.Request(url, headers={'User-Agent': 'guwen (github.com/ben84463-bot/guwen)', 'Accept': 'application/json'})
            b = urllib.request.urlopen(q, timeout=60).read()
            return json.loads((gzip.decompress(b) if b[:2] == b'\x1f\x8b' else b).decode('utf-8-sig'))
        except urllib.error.HTTPError as e:
            if e.code == 404: return []
            err = e
        except Exception as e: err = e
        time.sleep(5 * (k + 1))
    WARN.append(f'{url.split("/")[2]} {url.split("/")[-1]}：{err}'); return []
def num(x):
    try: return float(str(x).replace(',', '').strip() or 0)
    except ValueError: return 0.0
def roc(s): s = str(s).strip(); return f'{int(s[:-4]) + 1911}-{s[-4:-2]}-{s[-2:]}' if s.isdigit() and len(s) >= 6 else ''
rnd = lambda x: int(x + .5) if x >= 0 else -int(-x + .5)
def prices(L, code, *k):
    out = {}
    for r in L:
        o, h, l, c = (num(r.get(x)) for x in k[:4])
        if c > 0: out[r[code].strip()] = [o or c, h or c, l or c, c, rnd(num(r.get(k[4])) / 1000)]
    return out
twse = lambda L: prices(L, 'Code', 'OpeningPrice', 'HighestPrice', 'LowestPrice', 'ClosingPrice', 'TradeVolume')
tpex = lambda L: prices(L, 'SecuritiesCompanyCode', 'Open', 'High', 'Low', 'Close', 'TradingShares')
def inst(L):
    key = lambda r, w: next((v for k, v in r.items() if w in k.replace(' ', '')), 0)
    return {r['SecuritiesCompanyCode'].strip(): [rnd(num(key(r, w)) / 1000) for w in ('(ForeignDealersexcluded)-Difference', 'SecuritiesInvestmentTrustCompanies-Difference')] + [rnd(num(r.get('Dealers-Difference')) / 1000)] for r in L}
SRC = {'q': (TWSE + 'STOCK_DAY_ALL', 'twse_STOCK_DAY_ALL', twse, 900), 't': (TPEX + 'tpex_mainboard_quotes', 'tpex_mainboard_quotes', tpex, 600), 'n': (TPEX + 'tpex_3insti_daily_trading', 'tpex_3insti_daily_trading', inst, 400)}

# ---- 內部人：董監事持股餘額（每月）、持股轉讓事前申報（每日）
MOPS = 'https://mopsfin.twse.com.tw/opendata/'
INS = {1: ('https://openapi.twse.com.tw/v1/opendata/t187ap11_L', 'https://openapi.twse.com.tw/v1/opendata/t187ap12_L', 't187ap11_L.csv', 't187ap12_L.csv'),
       2: (TPEX + 'mopsfin_t187ap11_O', TPEX + 'mopsfin_t187ap12_O', 't187ap11_O.csv', 't187ap12_O.csv')}
def table(url, alt):
    """先讀 JSON 介面，讀不到改讀公開資訊觀測站的同一份 CSV。欄名去掉空白。"""
    L = js(url)
    if not L:
        try:
            q = urllib.request.Request(MOPS + alt, headers={'User-Agent': 'guwen (github.com/ben84463-bot/guwen)'})
            L = list(csv.DictReader(io.StringIO(urllib.request.urlopen(q, timeout=60).read().decode('utf-8-sig'))))
        except Exception as e: WARN.append(f'{alt}：{e}'); return []
    return [{str(k).strip(): (v or '').strip() if isinstance(v, str) else v for k, v in r.items()} for r in L if isinstance(r, dict)]
pick = lambda r, *k: next((r[x] for x in k if r.get(x) not in (None, '')), '')
def insider():
    f = os.path.join(DIR, 'insider.json')
    try: old = json.load(open(f, encoding='utf-8'))
    except (OSError, ValueError): old = {'m': {}, 'h': {}, 't': [], 'since': ''}
    D = json.loads(json.dumps(old))
    for mk, (u1, u2, c1, c2) in INS.items():
        H = {}; mon = ''
        for r in table(u1, c1):
            c = pick(r, '公司代號', 'SecuritiesCompanyCode'); t = pick(r, '職稱'); m = str(pick(r, '資料年月'))
            # 只算董事、監察人本人；法人代表人個人的持股不算。同一法人占多席時會重複列出，只算一次
            if not c or not t.endswith('本人') or not ('董事' in t or '監察人' in t): continue
            mon = max(mon, m)
            H.setdefault(c, {})[(pick(r, '姓名'), pick(r, '目前持股'), pick(r, '設質股數'))] = [num(pick(r, k)) for k in ('選任時持股', '目前持股', '設質股數')]
        if len(H) > 500 and mon:
            new = D['m'].get(str(mk)) != mon
            for c, g in H.items():
                a, b, z = (int(sum(v[i] for v in g.values())) for i in range(3)); o = D['h'].get(c)
                D['h'][c] = [a, b, z, (o[1] if new else o[3]) if o else None]
            D['m'][str(mk)] = mon
        T = []
        for r in table(u2, c2):
            c = pick(r, '公司代號', 'SecuritiesCompanyCode'); d = roc(pick(r, '出表日期', 'Date'))
            if not c or not d: continue
            two = lambda k: int(num(pick(r, k + '-自有持股')) + num(pick(r, k + '-保留運用決定權信託股數')))
            T.append([d, c, pick(r, '申報人身分', '申請人身分'), pick(r, '預定轉讓方式及股數-轉讓方式'), two('預定轉讓總股數'), two('目前持有股數'), pick(r, '有效轉讓期間'), mk])
        days = {t[0] for t in T}
        D['t'] = [t for t in D['t'] if not (t[7] == mk and t[0] in days)] + T
    if D['t']:
        D['t'].sort(key=lambda t: (t[0], t[1], -t[4])); last = datetime.date.fromisoformat(D['t'][-1][0])
        D['t'] = [t for t in D['t'] if t[0] >= (last - datetime.timedelta(200)).isoformat()]
        D['since'] = D['since'] or D['t'][0][0]
    if D != old: open(f, 'w', encoding='utf-8').write(json.dumps(D, ensure_ascii=False, separators=(',', ':')))
    print(f"內部人：持股 {len(D['h'])} 家、轉讓申報累計 {len(D['t'])} 筆")

# ---- 集保戶股權分散表（每週）：官方只留最新一週，漏掉的週次改讀公開備份
HFIRST = '2026-12-24'   # data.bin 已收到這一週
TDCC = 'https://opendata.tdcc.com.tw/getOD.ashx?id=1-5'; ARC = 'wirelessr/tdcc-opendata-archive'
def text(url):
    q = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (guwen; github.com/ben84463-bot/guwen)'})
    return urllib.request.urlopen(q, timeout=120).read().decode('utf-8-sig')
def tdcc(t):
    T = {}; d = ''
    for r in csv.DictReader(io.StringIO(t)):
        r = {k.strip(): (v or '').strip() for k, v in r.items() if k}
        T.setdefault(r['證券代號'], {})[int(r['持股分級'])] = (int(num(r['人數'])), int(num(r['股數']))); d = r['資料日期']
    out = {}
    for c, g in T.items():
        n = g.get(17, (0, 0))[1]
        if n and 15 in g and len(c) == 4: out[c] = [rnd(1e4 * g[15][1] / n), rnd(1e4 * sum(g.get(q, (0, 0))[1] for q in (12, 13, 14, 15)) / n), g[17][0], g[15][0], rnd(n / 1000)]
    return (f'{d[:4]}-{d[4:6]}-{d[6:8]}' if len(d) == 8 else ''), out
def holders():
    f = os.path.join(DIR, 'holders.json.gz')
    try: D = json.loads(gzip.open(f).read())
    except (OSError, ValueError): D = {'w': [], 'h': {}}
    old = set(D['w'])
    def put(d, h):
        if d > HFIRST and len(h) > 1500 and d not in D['h']: D['h'][d] = h
    try: put(*tdcc(text(TDCC)))
    except Exception as e: WARN.append(f'集保：{e!r}')
    try:
        y = datetime.date.today().year
        for u in sorted({int(HFIRST[:4]), y}):
            for x in js(f'https://api.github.com/repos/{ARC}/contents/snapshots/{u}'):
                d = x['name'][:10]
                if x['name'].endswith('.csv') and d > HFIRST and d not in D['h']: put(*tdcc(text(x['download_url'])))
    except Exception as e: WARN.append(f'集保備份：{e!r}')
    D['w'] = sorted(D['h'])[-52:]; D['h'] = {d: D['h'][d] for d in D['w']}
    if set(D['w']) != old:
        with open(f, 'wb') as o: o.write(gzip.compress(json.dumps(D, separators=(',', ':')).encode(), 9, mtime=0))
    print(f"集保：累計 {len(D['w'])} 週")

# ---- 注意與處置股票（每個交易日累積）
NOTE = [('https://openapi.twse.com.tw/v1/announcement/notice', '注意', 1), ('https://openapi.twse.com.tw/v1/announcement/punish', '處置', 1),
        (TPEX + 'tpex_trading_warning_information', '注意', 2), (TPEX + 'tpex_disposal_information', '處置', 2)]
def notice():
    f = os.path.join(DIR, 'notice.json')
    try: D = json.load(open(f, encoding='utf-8'))
    except (OSError, ValueError): D = {'since': '', 't': []}
    seen = {tuple(t[:3]) for t in D['t']}; n0 = len(seen)
    for u, kind, mk in NOTE:
        L = js(u)
        for r in L if isinstance(L, list) else []:
            c = str(pick(r, 'Code', 'SecuritiesCompanyCode')).strip(); d = roc(str(pick(r, 'Date')).replace('/', ''))
            if len(c) != 4 or not d or (d, c, kind) in seen: continue
            why = str(pick(r, 'TradingInfoForAttention', 'TradingInformation', 'ReasonsOfDisposition', 'DispositionReasons')); per = str(pick(r, 'DispositionPeriod'))
            if not why:   # 欄名若和預期不同，取最長的中文欄位
                why = max((str(v) for v in r.values()), key=len)
            D['t'].append([d, c, kind, (why + ('，處置期間 ' + per if per else ''))[:300], mk]); seen.add((d, c, kind))
    if D['t']:
        D['t'].sort(); D['since'] = D['since'] or D['t'][0][0]; last = datetime.date.fromisoformat(D['t'][-1][0])
        D['t'] = [t for t in D['t'] if t[0] >= (last - datetime.timedelta(200)).isoformat()]
    if len(seen) != n0: open(f, 'w', encoding='utf-8').write(json.dumps(D, ensure_ascii=False, separators=(',', ':')))
    print(f"注意與處置：累計 {len(D['t'])} 筆")

path = lambda d: os.path.join(DIR, d + '.json.gz')
def load(d):
    try: return json.loads(gzip.open(path(d)).read())
    except (OSError, ValueError): return None
def index():
    L = []
    for f in sorted(os.listdir(DIR)):
        D = load(f[:10]) if f.endswith('.json.gz') else None
        if D: L.append({'d': D['d'], 'x': D['x'], 'p': len(D['p']), 'b': 0, 'ok': D['ok']})
    return L
def main():
    os.makedirs(DIR, exist_ok=True)
    ix = {roc(r.get('Date')): num(r.get('TAIEX')) for r in js(TWSE + 'FMTQIK')}
    if not ix: print('讀不到大盤日期\n' + '\n'.join(WARN)); return 1
    todo = [d for d in sorted(ix) if d >= FIRST and ix[d] and not (load(d) or {}).get('ok')]
    now = {k: js(s[0]) for k, s in SRC.items()} if todo else {}
    for d in todo:
        got = {}
        for k, (u, folder, f, least) in SRC.items():
            L = now[k]
            if not L or roc(L[0].get('Date')) != d: L = js(f'{OLD}{folder}/{d}.json.gz')
            if L and roc(L[0].get('Date')) == d and len(L) >= least: got[k] = f(L)
        if 'q' not in got or 't' not in got: print(d, '還沒有完整的股價，下次再試'); continue
        P = {**got['q'], **got['t']}
        for c, v in got.get('n', {}).items():
            if c in P: P[c] = P[c] + v
        D = {'d': d, 'x': ix[d], 'p': P, 'b': {}, 'ok': int('n' in got)}
        with open(path(d), 'wb') as f: f.write(gzip.compress(json.dumps(D, separators=(',', ':')).encode(), 9, mtime=0))
        print(d, f"{len(P)} 檔", '' if D['ok'] else '（上櫃法人還沒有，下次再補）')
    new = json.dumps({'days': index()}, separators=(',', ':')); f = os.path.join(DIR, 'index.json')
    if not os.path.exists(f) or open(f, encoding='utf-8').read() != new: open(f, 'w', encoding='utf-8').write(new)
    try: insider()
    except Exception as e: WARN.append(f'內部人資料：{e!r}')
    for f, n in ((holders, '集保'), (notice, '注意與處置')):
        try: f()
        except Exception as e: WARN.append(f'{n}：{e!r}')
    if WARN: print('讀取時的問題：\n' + '\n'.join(WARN))
    print('完成'); return 0
def check():
    """停更太久就讓這次執行顯示失敗，GitHub 會寄信提醒。"""
    L = index(); last = L[-1]['d'] if L else FIRST
    n = (datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date() - datetime.date.fromisoformat(last)).days
    print(f'最新資料 {last}'); return 1 if n > 14 else 0
if __name__ == '__main__': sys.exit(check() if '--check' in sys.argv else main())
