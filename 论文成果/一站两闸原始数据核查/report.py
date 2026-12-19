from pathlib import Path
from read_raw import OUT,TEMP
import json

def main():
    r=json.loads((OUT/'核查指标.json').read_text(encoding='utf8'))
    mask=json.loads((TEMP/'view.json').read_text(encoding='utf8'))
    focus=[v for v in mask if v[16]==v[17]==0]
    assert len(focus)==972 and len(mask)==5342
    assert sum(v[12] is None and v[11]==0 and v[19]==0 for v in focus)==65
    assert sum(v[7]!=None and v[12]!=None for v in focus)==34
    assert sum(v[7] is None and v[12] is None for v in focus)==915
    for v in mask:
        assert v[5]==round(v[3]-v[4],4) and v[10]==round(v[8]-v[9],4)
        assert 0<=v[6]<=6 and 0<=v[11]<=12
        assert all(x==None for x in v[13:16])
        assert all((v[i] is None)==(v[j] is None) for i,j in [(7,26),(12,27)])
    t=(OUT/'report.template.html').read_text(encoding='utf8')
    dump=json.dumps([r,mask],ensure_ascii=False,separators=(',',':'),allow_nan=False).replace('<',r'\u003c')
    (OUT/'一站两闸数据核查.html').write_text(t.replace('__PAYLOAD__',dump),encoding='utf8')
    print('Verified',len(focus),len(mask))
if __name__=="__main__": main()
