import tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
from drive_oidc import Gateway,validate_bundle,sha,CHUNK
import json

class Tests(unittest.TestCase):
 def test_upload_partial(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/"monthly.csv";p.write_bytes(b'x'*(CHUNK+1))
   g=Gateway("https://script.google.com/macros/s/x/exec")
   r=Mock(status_code=308,headers={"Range":"bytes=0-1023"})
   g.http.put=Mock(side_effect=[r,Mock(status_code=201)])
   g.upload("https://www.googleapis.com/upload/drive/v3/files?upload_id=x",p)
   self.assertEqual(g.http.put.call_args_list[1].kwargs["headers"]["Content-Range"],f"bytes 1024-{CHUNK}/{CHUNK+1}")
 def test_wrong_endpoint(self):
  g=Gateway("https://script.google.com/macros/s/x/exec")
  g.http.put=Mock()
  with self.assertRaises(RuntimeError):g.upload("https://attacker.invalid/",Path("doesnotexist"))
  g.http.put.assert_not_called()
 def test_validate_manifest(self):
  with tempfile.TemporaryDirectory() as d:
   b=Path(d); month="2026_12"; files={}
   for group in ["Nano_Mid","Large_Mega","Unresolved"]:
    files[group]={}
    for e in ["csv","parquet"]:
     p=b/f"{month}_{group}.{e}";p.write_text("sample");files[group][e+"_sha256"]=sha(p)
   (b/"manifest.json").write_text(json.dumps({"month":month,"files":files}))
   self.assertEqual(len(validate_bundle(b)[2]),7)
   (b/f"{month}_Nano_Mid.csv").write_text("tampered")
   with self.assertRaises(RuntimeError):validate_bundle(b)
 def test_reject_non_google(self):
  for url in ["https://evil.example/macros/s/x/exec","http://script.google.com/macros/s/x/exec","https://script.google.com/macros/s/x/exec?x=1"]:
   with self.assertRaises(RuntimeError):Gateway(url)
if __name__=="__main__":unittest.main()

