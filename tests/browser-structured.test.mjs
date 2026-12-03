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

test('wrapped year words do not trigger telephone detection',()=>{
  const text='📄 Mainoris aasta-\ntel 1986 kuni 1991. Tel: 1986';
  const read=span=>[...text].slice(span.start,span.end).join('');
  const phone=analyzer.recognizeStructured(text).sensitive.filter(r=>r.kind==='PHONE_NUMBER');
  assert.equal(phone.length,1);
  assert.equal(phone[0].start,[...text].length-4);
  assert.equal(read(phone[0]),'1986');
  const candidate='📄 Tel: 1986';
  assert.ok(!analyzer.recognizeStructured(candidate,{dates:[{start:7,end:11,normalized:'1986'}]}).sensitive
    .some(r=>r.kind==='PHONE_NUMBER'));
});

test('forint and franc word forms preserve amount, surface and ambiguity',()=>{
  const text='📄 umbes 220 000 franki. 25 000 forintit. 50 Šveitsi franki.';
  const {money}=analyzer.recognizeStructured(text),chars=[...text];
  assert.deepEqual(money.map(({start,end,amounts,currency})=>[chars.slice(start,end).join(''),amounts[0],currency]),[
    ['220 000 franki','220000','FRANK'],['25 000 forintit','25000','HUF'],['50 Šveitsi franki','50','CHF'],
  ]);
});
