#!/usr/bin/env python3
"""Decodifica evidencia; nunca convierte datos sintéticos en validación de placa."""
import json,struct,sys
from pathlib import Path
MASK=(1<<64)-1
PATTERN=0x55aa55aa55aa55aa
EXPECTED_SUM=sum(a^PATTERN for a in range(0x80100000,0x80101000,8))&MASK
NAMES=['i_frio','i_caliente','d_frio','d_caliente']
def analyze(blob,session,ddr=None):
    out={'verdict':'INCOMPLETO','validacion_ila':'PENDIENTE_REVISION_MANUAL','limitacion':'Prueba dirigida, no exhaustiva; tiempos incluyen instrumentación.'}
    if len(blob)!=512:return dict(out,reason='Buzón truncado')
    w=struct.unpack('<64Q',blob)
    out.update(mode=w[2],nonce=w[1],status=w[3],phase=w[4],csr_i=w[8],csr_d=w[9])
    if w[0]!=0x4341434845543031 or w[1]!=session['nonce'] or w[2]!=session['mode'] or w[2]>3:
        return dict(out,reason='Magic, nonce o modo no coinciden con esta sesión')
    if w[3]!=1:
        return dict(out,verdict='FALLO_FUNCIONAL' if w[3] in [MASK,MASK-1] else 'INCOMPLETO',detail=[hex(v) for v in w[5:8]])
    if w[4]!=8 or w[8]!=(w[2]&1) or w[9]!=((w[2]>>1)&1):
        return dict(out,verdict='FALLO_FUNCIONAL',reason='Fase final o CSR incorrectos')
    records={name:dict(zip(['cycles','instructions','i_misses','d_misses','checksum'],w[16+5*i:21+5*i])) for i,name in enumerate(NAMES)}
    out['measurements']=records
    for name,record in records.items():
        expected=512 if name.startswith('i_') else EXPECTED_SUM
        if record['checksum']!=expected or record['cycles']==0 or record['instructions']==0:
            return dict(out,verdict='FALLO_FUNCIONAL',reason='Checksum o contadores básicos inválidos')
    if ddr is None:return dict(out,reason='Falta relectura física final de 64 KiB')
    if len(ddr)!=65536:return dict(out,verdict='FALLO_FUNCIONAL',reason='Relectura física truncada')
    for i,(actual,) in enumerate(struct.iter_unpack('<Q',ddr)):
        expected=(~((0x80100000+8*i)^PATTERN))&MASK
        if actual!=expected:return dict(out,verdict='FALLO_FUNCIONAL',reason=f'DDR final distinta en {hex(0x80100000+8*i)}')
    checks={}
    for bit,key,short in [(1,'i_misses','i'),(2,'d_misses','d')]:
        if w[2]&bit:
            cold=records[short+'_frio'][key];warm=records[short+'_caliente'][key]
            checks[short]=cold>=16 and warm*4<cold
    out['cache_evidence']=checks
    out['verdict']='FUNCIONAL_Y_CONTADORES_COMPATIBLES' if all(checks.values()) else 'CONTADORES_INCONCLUSOS'
    if w[2]==0:out['verdict']='CONTROL_SIN_CACHE_FUNCIONAL'
    return out
if __name__=='__main__':
    p=Path(sys.argv[1]);result=analyze((p/'mailbox.bin').read_bytes(),json.loads((p/'session.json').read_text()),(p/'datos_finales.bin').read_bytes() if (p/'datos_finales.bin').exists() else None)
    (p/'analisis.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
