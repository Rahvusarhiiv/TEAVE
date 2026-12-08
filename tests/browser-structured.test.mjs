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
  const text='aasta-\ntel 1986 kuni 1991. Tel: 1986';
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

test('historical crown and mark amounts include their minor units',()=>{
  const text='📄 arwele kr 25. Nimetatud 12 mrk. 50 p.; üks kroon 80; 470 krooni\n86 sendi';
  const rows=analyzer.detectMoneySpans(text);
  assert.deepEqual(rows.map(r=>[[...text].slice(r.start,r.end).join(''),r.amounts[0]]),[
    ['kr 25','25'],['12 mrk. 50 p.','12.50'],['üks kroon 80','1.80'],['470 krooni\n86 sendi','470.86'],
  ]);
});

test('historical minor units, price abbreviations and shared currency sums',()=>{
  const text='hind 50 penni; eest 25 p.; 20\npenni; üle 350 marga; antud 100\nmrg. tubaka; alghind 5 m. puudast\nklaaspuru — „ 2m.50p.; 1 ja 2 kr.; pikkus 5 m.';
  const rows=analyzer.detectMoneySpans(text);
  assert.deepEqual(rows.map(r=>[text.slice(r.start,r.end), r.amounts[0]]),[
    ['50 penni','0.50'],['25 p.','0.25'],['20\npenni','0.20'],['350 marga','350'],['100\nmrg.','100'],
    ['5 m.','5'],['2m.50p.','2.50'],['1','1'],['2 kr.','2'],
  ]);
});

test('labelled historical exchange numbers are not assigned a modern country code',()=>{
  const text='📞 telefonil: Västerås 35508, kuid Viide: Västerås 44404';
  const [hit]=analyzer.detectSensitiveSpans(text).filter(r=>r.kind==='PHONE_NUMBER');
  assert.equal(hit.normalised_phone,'35508');
  assert.equal(hit.validation,'labelled-local-exchange');
  assert.equal(hit.phone_country,undefined);
  assert.equal([...text].slice(hit.start,hit.end).join(''),'35508');
});

test('historical amounts and note denominations stay distinct from food weights and coordinates',()=>{
  const amounts=['tasuks päewaraha 3 mk. ja riide kulu\n1 mk. päema','ehk 3000-rublalise trahwiga',
    'on 1 mark 20 penni toobi eest','kui 6 naela leiba, 1 nael wõid ja 1 nael worsti'].join('; ');
  assert.deepEqual(analyzer.detectMoneySpans(amounts).map(r=>[amounts.slice(r.start,r.end),r.amounts[0]]),
    [['3 mk.','3'],['1 mk.','1'],['3000-rublalise','3000'],['1 mark 20 penni','1.20']]);
  assert.equal(analyzer.detectMoneySpans('240 000 naelsterlingit')[0].currency,'GBP');
  for(const [suffix,tail] of [['margalised','10.000'],['Ida--\nmarga suuruses','25.000']]){
    const text=`📜 50, 100,\n200, 500, 1.000, 5.000 ja ${tail} ${suffix}`;
    const {money,sensitive}=analyzer.recognizeStructured(text);
    assert.equal(money.length,1);
    assert.equal(money[0].amount_kind,'denominations');
    assert.deepEqual(money[0].amounts,['50','100','200','500','1000','5000',tail.replace('.','')]);
    assert.equal([...text].slice(money[0].start,money[0].end).join(''),text.slice(3));
    assert.ok(!sensitive.some(row=>row.kind==='GEO_COORDINATE'));
  }
});

test('allow adjoining explicit business and VAT labels but not other alphanumeric strings',()=>{
  const text='📄 EE102830657KMKR number · 17177748Registrikood · 17177748Item · EE102830657Item';
  const rows=analyzer.detectSensitiveSpans(text);
  assert.deepEqual(rows.map(row=>[row.kind,[...text].slice(row.start,row.end).join('')]),
    [['VAT_CODE','EE102830657'],['REGISTRY_CODE','17177748']]);
});

test('IP evidence avoids version numbers and prose punctuation',()=>{
  const text='🧩 v1.2.3.4 versioon 2.3.4.5; ::::; ::; IP 192.0.2.1. IPv6: [::ffff:192.0.2.128]';
  assert.deepEqual(analyzer.recognizeStructured(text).sensitive.filter(r=>r.kind==='IP_ADDRESS')
    .map(r=>[...text].slice(r.start,r.end).join('')),['192.0.2.1','::ffff:192.0.2.128']);
});

test('decimal coordinates before sentence punctuation keep their exact offsets',()=>{
  const text='📍 Koordinaadid: 59.4370, 24.7536.';
  const [span]=analyzer.recognizeStructured(text).sensitive;
  assert.equal(span.kind,'GEO_COORDINATE');
  assert.equal([...text].slice(span.start,span.end).join(''),'59.4370, 24.7536');
});
