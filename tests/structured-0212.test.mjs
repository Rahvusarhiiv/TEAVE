import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createStructuredAnalyzer} from '../python/teave/_browser_structured.mjs';
const analyzer=createStructuredAnalyzer(()=>undefined);
test('repair wrapped URL syntax while preserving archival offsets',()=>{
  for(const url of ['https://scaledagi-\nleframework.com','https://www.\nopengroup.org/archimate',
    'https://itbac.eu/lukka-\nme-umber/','https://copilot.microsoft.com/\n137']){
    const text='📜 '+url+'.';
    const [row]=analyzer.detectSensitiveSpans(text);
    assert.equal(row.normalized_url,url.replace('gi-\n','gi').replace('\n',''));
    assert.equal(Array.from(text).slice(row.start,row.end).join(''),url);
  }
  assert.deepEqual(analyzer.detectSensitiveSpans('kaupa (näiteks.NET arendaja'),[]);
  assert.deepEqual(analyzer.detectMoneySpans('LINK LS430 Aurora'),[]);
  assert.equal(analyzer.detectMoneySpans('Ls 6800')[0].currency,'LATS');
});
