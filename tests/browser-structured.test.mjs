import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createStructuredAnalyzer} from '../python/teave/_browser_structured.mjs';

const analyzer=createStructuredAnalyzer(()=>undefined);

test('rules repair OCR whitespace without losing original Unicode offsets',()=>{
  const text='📄 35, 15 EUR; www.euas.\neu.';
  const {money,sensitive}=analyzer.recognizeStructured(text);
  const slice=({start,end})=>[...text].slice(start,end).join('');
  assert.equal(slice(money[0]),'35, 15 EUR');
  assert.equal(money[0].amounts[0],'35.15');
  const url=sensitive.find(span=>span.normalized_url==='www.euas.eu');
  assert.equal(slice(url),'www.euas.\neu');
});

test('a ticket number is checked against an existing full date',()=>{
  const text='Pileti nr 261120823530';
  const {sensitive}=analyzer.recognizeStructured(text,{dates:[{normalized:'2026-11-20'}]});
  const hit=sensitive.find(span=>span.kind==='DATE_BEARING_NUMBER');
  assert.equal(hit.matched_date,'2026-11-20');
  assert.equal(text.slice(hit.start,hit.end),'261120823530');
  assert.ok(!analyzer.recognizeStructured(text,{dates:[{normalized:'2026'}]}).sensitive
    .some(span=>span.kind==='DATE_BEARING_NUMBER'));
});
