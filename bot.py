import os, json, sqlite3, re, time, logging
from pathlib import Path
from datetime import datetime
from urllib.request import Request, urlopen
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parent
STATUSES = {'diterima':'Laporan diterima — menunggu validasi','report':'Sudah report supplier','refund':'Proses refund','replace':'Proses replace','selesai':'Selesai','ditolak':'Ditolak'}
REQUEST_STATUSES = {'diterima':'Diterima','dicari':'Stok sedang dicari','tersedia':'Stok tersedia — silakan cek bot order','ditutup':'Ditutup'}
MENU = [['Katalog Reseller','Request Stok'],['Klaim Garansi','Cek Status Garansi'],['Riwayat Klaim','Hubungi Admin']]
EMAIL = re.compile(r'^[^\s@|]+@[^\s@|]+\.[^\s@|]+$')

class Store:
    def __init__(self,path):
        self.db=sqlite3.connect(path)
        self.db.row_factory=sqlite3.Row
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS claims(id INTEGER PRIMARY KEY, uid INTEGER NOT NULL, product TEXT, variant TEXT, issue TEXT, status TEXT DEFAULT 'diterima', note TEXT DEFAULT '', update_id INTEGER UNIQUE, created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS accounts(claim_id INTEGER NOT NULL, code TEXT NOT NULL, email TEXT NOT NULL, purchase TEXT NOT NULL, FOREIGN KEY(claim_id) REFERENCES claims(id));
        CREATE TABLE IF NOT EXISTS requests(id INTEGER PRIMARY KEY, uid INTEGER NOT NULL, product TEXT, variant TEXT, qty INTEGER, status TEXT DEFAULT 'diterima', note TEXT DEFAULT '', update_id INTEGER UNIQUE, created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE INDEX IF NOT EXISTS account_lookup ON accounts(code COLLATE NOCASE,email COLLATE NOCASE);
        ''')
    def claim(self,uid,txt,update_id):
        old=self.db.execute('SELECT id FROM claims WHERE update_id=?',(update_id,)).fetchone()
        if old: return old['id'], False
        lines=[x.strip() for x in txt.splitlines() if x.strip()]
        head=[x.strip() for x in lines[0].split('|')] if lines else []
        if len(head)!=3 or not all(head) or len(lines)<2 or len(lines)>51 or any(len(x)>150 for x in head): raise ValueError('Gunakan format produk | variasi | kendala, lalu 1–50 baris akun.')
        items=[]; seen=set()
        for line in lines[1:]:
            fields=[x.strip() for x in line.split('|')]
            if len(fields)!=3: raise ValueError('Setiap baris: kode unik | email | tanggal beli.')
            code,email,date=fields
            if not code or len(code)>100 or len(email)>254 or not EMAIL.fullmatch(email): raise ValueError('Kode unik atau email tidak valid.')
            try: datetime.strptime(date,'%d/%m/%Y')
            except ValueError: raise ValueError('Tanggal harus DD/MM/YYYY.') from None
            key=(code.casefold(),email.casefold())
            if key in seen: raise ValueError('Ada akun duplikat dalam laporan.')
            seen.add(key)
            duplicate=self.db.execute("SELECT 1 FROM accounts a JOIN claims c ON c.id=a.claim_id WHERE a.code=? COLLATE NOCASE AND a.email=? COLLATE NOCASE AND c.status!='ditolak'",(code,email)).fetchone()
            if duplicate: raise ValueError('Ada akun yang sudah pernah diklaim dengan kode tersebut. Hubungi admin untuk pengecekan.')
            items.append((code,email,date))
        with self.db:
            cid=self.db.execute('INSERT INTO claims(uid,product,variant,issue,update_id) VALUES(?,?,?,?,?)',(uid,*head,update_id)).lastrowid
            self.db.executemany('INSERT INTO accounts VALUES(?,?,?,?)',[(cid,*item) for item in items])
        return cid, True
    def request(self,uid,txt,update_id):
        old=self.db.execute('SELECT id FROM requests WHERE update_id=?',(update_id,)).fetchone()
        if old: return old['id'],False
        fields=[x.strip() for x in txt.split('|')]
        if len(fields)!=3 or not all(fields) or any(len(x)>150 for x in fields): raise ValueError('Gunakan format produk | variasi | jumlah.')
        try: qty=int(fields[2])
        except ValueError: raise ValueError('Jumlah harus angka.') from None
        if not 1<=qty<=100000: raise ValueError('Jumlah harus 1–100.000.')
        with self.db: rid=self.db.execute('INSERT INTO requests(uid,product,variant,qty,update_id) VALUES(?,?,?,?,?)',(uid,*fields[:2],qty,update_id)).lastrowid
        return rid,True
    def get(self,table,ident,uid=None):
        assert table in ('claims','requests')
        q=f'SELECT * FROM {table} WHERE id=?'; args=[ident]
        if uid is not None: q+=' AND uid=?'; args.append(uid)
        return self.db.execute(q,args).fetchone()
    def listing(self,table,uid=None,pending=False):
        assert table in ('claims','requests')
        filters=[]; args=[]
        if uid is not None: filters.append('uid=?'); args.append(uid)
        if pending: filters.append("status NOT IN ('selesai','ditolak','ditutup','tersedia')")
        return self.db.execute(f'SELECT * FROM {table}'+(' WHERE '+' AND '.join(filters) if filters else '')+' ORDER BY id DESC LIMIT 20',args).fetchall()
    def update(self,table,ident,status,note):
        assert table in ('claims','requests')
        if status not in (STATUSES if table=='claims' else REQUEST_STATUSES): raise ValueError('Status tidak valid.')
        if len(note)>500: raise ValueError('Catatan maksimal 500 karakter.')
        with self.db: self.db.execute(f'UPDATE {table} SET status=?,note=? WHERE id=?',(status,note,ident))
    def accounts(self,ident): return self.db.execute('SELECT * FROM accounts WHERE claim_id=?',(ident,)).fetchall()

class Bot:
    def __init__(self,token,admins,store):
        self.token=token; self.admins=admins; self.store=store; self.states={}
    def api(self,method,**payload):
        request=Request(f'https://api.telegram.org/bot{self.token}/{method}',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
        try:
            with urlopen(request,timeout=65) as response: result=json.load(response)
        except HTTPError as e: raise RuntimeError(f'Telegram HTTP {e.code}') from None
        if not result.get('ok'): raise RuntimeError('Telegram API error')
        return result['result']
    def send(self,uid,text,menu=False):
        for start in range(0,len(text),3500):
            payload={'chat_id':uid,'text':text[start:start+3500]}
            if menu: payload['reply_markup']={'keyboard':MENU,'resize_keyboard':True}
            self.api('sendMessage',**payload)
    def safe_send(self,uid,text):
        try: self.send(uid,text)
        except Exception: logging.warning('Notifikasi gagal; status tetap tersimpan.')
    def notify(self,text):
        for admin in self.admins: self.safe_send(admin,text)
    def describe(self,table,r):
        prefix='FBR' if table=='claims' else 'REQ'; statuses=STATUSES if table=='claims' else REQUEST_STATUSES
        body=f"{prefix}-{r['id']:06d}\nProduk: {r['product']} | {r['variant']}\nStatus: {statuses[r['status']]}"
        if table=='requests': body+=f"\nJumlah: {r['qty']}"
        else: body+=f"\nJumlah akun: {len(self.store.accounts(r['id']))}"
        if r['note']: body+='\nCatatan: '+r['note']
        return body
    def ident(self,text):
        match=re.fullmatch(r'(?:FBR-|REQ-)?(\d{1,12})',text.strip(),re.I)
        if not match: raise ValueError('ID tidak valid.')
        return int(match[1])
    def admin(self,uid,text):
        parts=text.split(maxsplit=3); cmd=parts[0]
        if cmd=='/admin':
            self.send(uid,'ADMIN FEBRIANSTORE\n/antrian — klaim pending\n/stokrequest — request stok pending\n/detail FBR-000001 — detail akun\n/update FBR-000001 report Catatan publik\n/update FBR-000001 refund Catatan publik\n/update FBR-000001 replace Catatan publik\n/update FBR-000001 selesai Catatan publik\n/update FBR-000001 ditolak Alasan\n/requestupdate REQ-000001 dicari Catatan publik\nStatus request: diterima, dicari, tersedia, ditutup.\nCatatan update dikirim ke buyer.'); return
        table='requests' if cmd in ('/stokrequest','/requestupdate') else 'claims'
        if cmd in ('/antrian','/stokrequest'):
            rows=self.store.listing(table,pending=True); self.send(uid,'20 data terbaru yang pending:\n\n'+'\n\n'.join(self.describe(table,r) for r in rows) if rows else 'Tidak ada data pending.'); return
        if len(parts)<2: raise ValueError('Sertakan ID laporan.')
        ident=self.ident(parts[1]); r=self.store.get(table,ident)
        if not r: raise ValueError('Data tidak ditemukan.')
        if cmd=='/detail':
            accounts='\n'.join(f"{a['code']} | {a['email']} | {a['purchase']}" for a in self.store.accounts(ident))
            self.send(uid,self.describe(table,r)+f"\nKendala: {r['issue']}\nTelegram ID: {r['uid']}\n\n"+accounts); return
        if len(parts)<3: raise ValueError('Sertakan status baru.')
        self.store.update(table,ident,parts[2].lower(),parts[3] if len(parts)>3 else '')
        result=self.describe(table,self.store.get(table,ident)); self.send(uid,'Status diperbarui.\n'+result); self.safe_send(r['uid'],'Update Febrianstore:\n'+result)
    def handle(self,update):
        m=update.get('message',{}); chat=m.get('chat',{}); uid=m.get('from',{}).get('id'); text=m.get('text','').strip()
        if chat.get('type')!='private' or not uid or not text: return
        try:
            cmd=text.split()[0]
            if cmd=='/id': self.send(uid,f'Telegram ID kamu: {uid}'); return
            if cmd in ('/admin','/antrian','/stokrequest','/detail','/update','/requestupdate'):
                if uid not in self.admins: self.send(uid,'Akses admin tidak tersedia.'); return
                self.admin(uid,text); return
            if text in ('/start','/cancel','/menu'):
                self.states.pop(uid,None); self.send(uid,'FEBRIANSTORE SUPPORT\nAkses Premium, Harga Bersahabat.\nPilih layanan di bawah.',True); return
            if text=='Katalog Reseller':
                self.states.pop(uid,None); self.send(uid,(ROOT/'catalog.txt').read_text(encoding='utf-8')); return
            if text=='Hubungi Admin':
                self.states.pop(uid,None); self.send(uid,'Transaksi: @febrianstore_transaksi\nGaransi: @Admgrasi\nOwner: @febrianstore'); return
            if text=='Klaim Garansi':
                self.states[uid]='claim'; self.send(uid,'Kirim satu pesan (satu produk dan variasi, maks. 50 akun):\n\nCapCut Pro | 28D | Backfree\nAMD-123 | akun@example.com | 08/12/2026\nAMD-456 | akun2@example.com | 09/12/2026\n\nJangan kirim password/2FA. Bukti transaksi dapat dikirim pribadi ke admin jika diminta. /cancel untuk batal.'); return
            if text=='Request Stok':
                self.states[uid]='request'; self.send(uid,'Kirim: produk | variasi | jumlah\nContoh: Spotify | Inplan 1B | 100\nRequest bukan pesanan atau jaminan stok. /cancel untuk batal.'); return
            if text=='Cek Status Garansi':
                self.states[uid]='status'; self.send(uid,'Kirim ID klaim, contoh FBR-000001.'); return
            if text=='Riwayat Klaim':
                self.states.pop(uid,None); rows=self.store.listing('claims',uid=uid); self.send(uid,'\n\n'.join(self.describe('claims',r) for r in rows) if rows else 'Belum ada klaim.'); return
            state=self.states.get(uid)
            if state=='claim':
                ident,new=self.store.claim(uid,text,update['update_id']); self.states.pop(uid,None); self.send(uid,'Laporan diterima, belum disetujui.\n'+self.describe('claims',self.store.get('claims',ident,uid)))
                if new: self.notify(f'Klaim baru FBR-{ident:06d}.\nCek: /detail FBR-{ident:06d}')
            elif state=='request':
                ident,new=self.store.request(uid,text,update['update_id']); self.states.pop(uid,None); self.send(uid,self.describe('requests',self.store.get('requests',ident,uid)))
                if new: self.notify('Request stok baru:\n'+self.describe('requests',self.store.get('requests',ident)))
            elif state=='status':
                r=self.store.get('claims',self.ident(text),uid); self.states.pop(uid,None); self.send(uid,self.describe('claims',r) if r else 'Klaim tidak ditemukan pada akun Telegram kamu.')
            else: self.send(uid,'Pilih menu yang tersedia atau ketik /start.',True)
        except ValueError as e: self.send(uid,str(e))
    def run(self):
        self.api('setMyCommands',commands=[{'command':'start','description':'Menu utama'},{'command':'cancel','description':'Batalkan input'},{'command':'id','description':'Lihat ID Telegram'},{'command':'admin','description':'Menu admin (khusus petugas)'}])
        offset=0
        while True:
            try:
                updates=self.api('getUpdates',offset=offset,timeout=40,allowed_updates=['message'])
                for u in updates:
                    try: self.handle(u)
                    except Exception: logging.warning('Gagal memproses update %s.',u['update_id'])
                    offset=u['update_id']+1
            except Exception: logging.warning('Koneksi Telegram bermasalah.'); time.sleep(5)

if __name__=='__main__':
    logging.basicConfig(level=logging.INFO)
    token=os.environ.get('BOT_TOKEN','').strip()
    if not token: raise SystemExit('Set BOT_TOKEN di environment terlebih dahulu.')
    admins={int(x.strip()) for x in os.environ.get('ADMIN_IDS','').split(',') if x.strip()}
    if not admins: logging.warning('ADMIN_IDS belum diisi. Menu admin belum aktif; gunakan /id untuk mengetahui ID.')
    Bot(token,admins,Store(os.environ.get('DB_PATH',str(ROOT/'support.sqlite3')))).run()
