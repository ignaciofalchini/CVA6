import struct,unittest
from analizar import analyze,EXPECTED_SUM,PATTERN,MASK
class EvidenceTests(unittest.TestCase):
 def fixture(self,mode=3):
  w=[0]*64;w[:5]=[0x4341434845543031,123,mode,1,8];w[8:10]=[mode&1,mode>>1]
  for i in range(4):w[16+i*5:21+i*5]=[10000,3000,128 if i==0 else 1,256 if i==2 else 0,512 if i<2 else EXPECTED_SUM]
  data=b''.join(struct.pack('<Q',(~(a^PATTERN))&MASK) for a in range(0x80100000,0x80110000,8))
  return w,dict(nonce=123,mode=mode),data
 def result(self,w,s,d):return analyze(struct.pack('<64Q',*w),s,d)
 def test_modes(self):
  for m in range(4):
   w,s,d=self.fixture(m);self.assertIn(self.result(w,s,d)['verdict'],['CONTROL_SIN_CACHE_FUNCIONAL','FUNCIONAL_Y_CONTADORES_COMPATIBLES'])
 def test_replay(self):
  w,s,d=self.fixture();s['nonce']=124;self.assertEqual(self.result(w,s,d)['verdict'],'INCOMPLETO')
 def test_silent_cache_bypass(self):
  w,s,d=self.fixture();w[18]=0;w[29]=0;self.assertEqual(self.result(w,s,d)['verdict'],'CONTADORES_INCONCLUSOS')
 def test_ddr_corrupt(self):
  w,s,d=self.fixture();self.assertEqual(self.result(w,s,d[:-8]+b'\0'*8)['verdict'],'FALLO_FUNCIONAL')
 def test_trap(self):
  w,s,d=self.fixture();w[3]=MASK-1;self.assertEqual(self.result(w,s,d)['verdict'],'FALLO_FUNCIONAL')
 def test_stuck(self):
  w,s,d=self.fixture();w[3]=0;self.assertEqual(self.result(w,s,d)['verdict'],'INCOMPLETO')
 def test_wrong_checksum(self):
  w,s,d=self.fixture();w[35]^=1;self.assertEqual(self.result(w,s,d)['verdict'],'FALLO_FUNCIONAL')
 def test_no_dump(self):
  w,s,d=self.fixture();self.assertEqual(self.result(w,s,None)['verdict'],'INCOMPLETO')
if __name__=='__main__':unittest.main()
