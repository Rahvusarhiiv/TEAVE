import {test} from 'node:test';
import assert from 'node:assert/strict';
import {wordpieceOffsets,SourceAlignmentError} from '../python/teave/_browser_spans.mjs';

test('FinBERT unknown pieces consume whole BERT basic tokens',()=>{
  const rows=[
    ['teksti☀tuntematon Ilse Hammar',['[UNK]']],
    ['甲。龘龘 Ilse Hammar',['[UNK]','[UNK]','[UNK]','[UNK]']],
    ['teksti\uE000 Ilse Hammar',['teksti']],
    ['abc_def [MASK] Ilse Hammar',['abc','_','def','[MASK]']],
  ];
  for(const [text,head] of rows){
    const tail=['Il','##se','Ham','##mar'];
    const pieces=['[CLS]',...head,...tail,'[SEP]'];
    const offsets=wordpieceOffsets(text,pieces);
    assert.deepEqual(offsets.slice(-5,-1).map(({start,end})=>text.slice(start,end)),['Il','se','Ham','mar']);
    assert.equal(offsets[0],null);
    assert.equal(offsets.at(-1),null);
    head.forEach((value,i)=>{if(value.startsWith('['))assert.equal(offsets[i+1],null);});
  }
});

test('unexpected tokens never jump ahead to a later copy of a name',()=>{
  assert.throws(()=>wordpieceOffsets('Ilse X Ilse',['[CLS]','Il','##se','Il','##se','[SEP]']),SourceAlignmentError);
});
