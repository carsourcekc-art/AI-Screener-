"""Private backtest Drive access using the existing OIDC gateway.
No credentials, public shares, destructive file operations or original overwrite.
"""
import base64, hashlib, io, os, re, sys, tempfile, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"weekly_tradingview/daily"))
import drive_oidc
drive_oidc.AUD="backtest-drive:1388342834"
ROOT="1eMDCT0ex-A46XJRPTVowm0HA1rn-oSgJ"
README="1gIFckHbabYSv5gZx4FNHm9RQLaGlDydd"
STAGING="1z0v9FvWtR-lTi_hzXj1IQpCinzuIMkHf"
CHUNK=8*1024*1024

class BacktestDrive:
    def __init__(self,url=None):
        self.gateway=drive_oidc.Gateway(url or os.environ["BACKTEST_GATEWAY_URL"])
    def stat(self,file_id):
        result=self.gateway.control("stat",id=file_id)
        if result.get("id")!=file_id or result.get("shared") is not False or result.get("trashed") is not False:
            raise RuntimeError("Private Drive metadata not verified")
        return result
    def list(self,folder_id=ROOT):
        seen=set(); token=None
        while True:
            args={"id":folder_id}
            if token: args["pageToken"]=token
            r=self.gateway.control("browse",**args)
            for m in r["files"]:
                if m.get("parents")!=[folder_id] or m["id"] in seen or m.get("shared") is not False or m.get("trashed") is not False:
                    raise RuntimeError("Unverified listing")
                seen.add(m["id"]);yield m
            token=r.get("nextPageToken")
            if not token: return
    def read(self,m,offset,length):
        checksum=m.get("sha256Checksum")
        if not isinstance(checksum,str) or not re.fullmatch("[0-9a-f]{64}",checksum):
            raise RuntimeError("No verified SHA256; file is not eligible for byte reads")
        size=int(m["size"]); length=min(length,size-offset)
        if length<=0: return b""
        if not 0<=offset<size or length>CHUNK: raise ValueError("Invalid byte range")
        for i in range(3):
            try:
                r=self.gateway.control("read_range",id=m["id"],sha=checksum,offset=offset,length=length)
                b=base64.b64decode(r["base64"],validate=True)
                if r.get("id")!=m["id"] or r.get("offset")!=offset or r.get("length")!=length or r.get("size")!=size or r.get("sha")!=checksum or len(b)!=length:
                    raise RuntimeError("Invalid read receipt")
                return b
            except (RuntimeError,KeyError,ValueError):
                if i==2: raise RuntimeError("Backtest byte range not verified") from None
                time.sleep(2**i)
    def download(self,file_id,destination):
        m=self.stat(file_id); dest=Path(destination); size=int(m["size"])
        if dest.exists(): raise FileExistsError(dest)
        h=hashlib.sha256()
        with tempfile.NamedTemporaryFile(dir=dest.parent,delete=False) as f:
            p=Path(f.name)
            try:
                for offset in range(0,size,CHUNK):
                    b=self.read(m,offset,CHUNK); h.update(b);f.write(b)
                f.flush()
                if h.hexdigest()!=m["sha256Checksum"] or p.stat().st_size!=size:
                    raise RuntimeError("Downloaded file checksum mismatch")
            except BaseException:
                p.unlink(missing_ok=True);raise
        try:
            os.link(p,dest) # no overwrite, even if another process created the file
        finally:
            p.unlink(missing_ok=True)
        return m
    def open(self,file_id):
        """Seekable ranged read for projected Parquet columns; validate full SHA before using downloaded complete files."""
        return io.BufferedReader(_RangeFile(self,self.stat(file_id)),buffer_size=CHUNK)
    def publish_revision(self,staged_id,parent_id,name,sha,size):
        """Copy a checked staging file to a new versioned name. Refuses a conflicting name."""
        r=self.gateway.control("publish_revision",sourceId=staged_id,parentId=parent_id,name=name,sha=sha,size=size)
        if not r.get("verified") or r.get("sha")!=sha or r.get("size")!=size:
            raise RuntimeError("Revision not verified")
        return r

class _RangeFile(io.RawIOBase):
    def __init__(self,drive,m):
        self.drive=drive;self.m=m;self.size=int(m["size"]);self.pos=0;self.start=-1;self.block=b""
    def readable(self): return True
    def seekable(self): return True
    def tell(self): return self.pos
    def seek(self,offset,whence=0):
        pos=offset if whence==0 else self.pos+offset if whence==1 else self.size+offset if whence==2 else -1
        if pos<0:raise ValueError("Invalid seek")
        self.pos=pos;return pos
    def readinto(self,b):
        if self.closed:raise ValueError("Closed file")
        if self.pos>=self.size:return 0
        count=min(len(b),self.size-self.pos); n=0
        while n<count:
            start=self.pos//CHUNK*CHUNK
            if start!=self.start:
                self.block=self.drive.read(self.m,start,CHUNK);self.start=start
            off=self.pos-self.start; take=min(count-n,len(self.block)-off)
            if take<=0:raise RuntimeError("Invalid range data")
            b[n:n+take]=self.block[off:off+take];self.pos+=take;n+=take
        return n

def preflight():
    d=BacktestDrive()
    items=list(d.list(ROOT))
    if not any(m.get("id")==README for m in items):
        raise RuntimeError("Expected private backtest README not listed")
    with tempfile.TemporaryDirectory() as tmp:
        d.download(README,Path(tmp)/"README.txt")
    # The staging scope must also persist. No write or source jobs occur in this check.
    d.stat(STAGING)
    print("PASS: private backtest folder listing and complete existing file SHA256 verified")
if __name__=="__main__":preflight()
