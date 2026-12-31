import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createStructuredAnalyzer,paymentCardNetworks,paymentCardSpans} from '../python/teave/_browser_structured.mjs';

const analyzer=createStructuredAnalyzer(()=>undefined);

test('typeset spaces preserve source offsets for combined and direct extraction',()=>{
  const plain='📚 50 000 eurot; 4111 1111 1111 1111; EE38 2200 2210 2014 5685; Anna Tamm';
  const options={language:'et',denylist:['Anna\u202fTamm']};
  const expected=analyzer.recognizeStructured(plain,options);
  assert.deepEqual(expected.money[0].amounts,['50000']);
  assert.deepEqual(expected.sensitive.map(s=>s.kind),['CREDIT_CARD','IBAN_CODE','DENYLIST_MATCH']);
  for(const space of '\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u202f\u205f\u3000'){
    const text=plain.replaceAll(' ',space);
    assert.deepEqual(analyzer.recognizeStructured(text,options),expected);
    assert.deepEqual(analyzer.detectMoneySpans(text,options),expected.money);
    assert.deepEqual(analyzer.detectSensitiveSpans(text,options),expected.sensitive);
    const card='4111 1111 1111 1111'.replaceAll(' ',space);
    assert.deepEqual(paymentCardNetworks(card),['Visa']);
    assert.equal(paymentCardSpans(text)[0].start,text.indexOf(card));
    assert.equal(analyzer.maskSensitiveText(card),card.replace(/\d/g,'x'));
    assert.ok(analyzer.validIban('EE38 2200 2210 2014 5685'.replaceAll(' ',space)));
  }
  assert.deepEqual(paymentCardSpans('4111 1111\n1111 1111'),[]);
  assert.deepEqual(analyzer.detectSensitiveSpans('EE38 4111 1111 1111 1111').map(s=>s.kind),['IBAN_CODE']);
});

test('alternative amounts are separate but kuni shares the scale and currency',()=>{
  const amounts=text=>analyzer.detectMoneySpans(text,{language:'et'});
  const s='50 000, 100 000 või 500 000 dollarit aastas?';
  const rows=amounts(s);
  assert.deepEqual(rows.map(r=>s.slice(r.start,r.end)),['50 000','100 000','500 000 dollarit']);
  assert.deepEqual(rows.map(r=>r.amounts[0]),['50000','100000','500000']);
  assert.ok(rows.every(r=>r.currency==='DOLLAR'));
  const range=amounts('11 kuni 13 miljardit dollarit');
  assert.equal(range.length,1);
  assert.deepEqual(range[0].amounts,['11','13']);
  assert.deepEqual(range[0].multipliers,[1e9,1e9]);
});

test('mixed thousands, fractions and apartment identifiers',()=>{
  for(const [text,amount] of [['5 000.000 marga','5000000'],['1.000 000 marka','1000000'],
    ['1/2 penni','0.005'],['2 1/2 penni','0.025']]){
    const [row]=analyzer.detectMoneySpans(text);
    assert.deepEqual(row.amounts,[amount]);assert.equal(text.slice(row.start,row.end),text);
  }
  assert.deepEqual(analyzer.detectMoneySpans('Tallinnas, Majaka tän. nr. 17, kr. 2, müüakse...'),[]);
});

test('historical marks and pennies stay one amount, including matching written restatements',()=>{
  const examples=[
    ['nelikümmendwiie\ntuhat kuussada kaheksateist (45.618) marka 49 p.','45618.49'],
    ['Kaks miljoni seitsesada nelikümmendwiis tuhat seitsesada kakskümmend marka 40 penni','2745720.40'],
    ['üks miljon ükssada wiiskümmendüheksa\ntuhat kuussada kakskümmendwiis (1.159.625)\nmarka 58 penni','1159625.58'],
    ['Mrk. 83.038.410 —\n(Kaheksakümmendkolm miljoni kolmkümmendkaheksa tuhat nelisada kümme marka)','83038410'],
    ['7.151.961 60\n(Seitse miljoni sadawiiskümmendüks tuhat üheksasada kuuskümmendüks marka 60 penni)','7151961.60'],
    ['1.150.625 marga 58 penni','1150625.58'],
    ['373.750 marka 25 penni','373750.25'],
    ['1.030.379.520 marka 74 penni.\n(Üks miljard kolmkümmend miljoni kolmsada-\nseitsekümmendüheksa tuhat wiissada kakskümmend\nmarka 74 penni)','1030379520.74'],
  ];
  for(const [text,amount] of examples){
    const [{start,end,currency,amounts},...rest]=analyzer.detectMoneySpans(text,{language:'et'});
    assert.deepEqual([text.slice(start,end),currency,amounts,rest],[text,'MARK',[amount],[]]);
  }
  assert.equal(analyzer.detectMoneySpans('373 marka (kakssada marka)',{language:'et'}).length,2);
});

test('Estonian price clauses allow locally shared currency without matching unrelated numbers',()=>{
  const examples=[
    ['10 miljoni krooni eest, millest kahe kuuga maksti ära umbes 3,5 miljonit.', [10e6,3.5e6]],
    ['1994. aastal oli 209 miljonit krooni, jõudis 309 miljonini 1997. aastal.',[209e6,309e6]],
    ['2075-lt 5103 kroonini.',[2075,5103]],
    ['21,7 miljonit (arvutuslikult oleks pidanud laekuma 26,7 miljonit) krooni.',[21.7e6,26.7e6]],
    ['ühelises toas maksis 180, kahelises 140 ja kolmelises 100 krooni nädalas',[180,140,100]],
    ['veel 200 000 Rootsi krooniga tomograafi',[200000]],
    ['eest kaht miljonit krooni',[2000000]],
  ];
  for(const [text,values] of examples){
    const {money}=analyzer.recognizeStructured(text,{language:'et'});
    assert.deepEqual(money.map(r=>Number(r.amounts[0])*r.multipliers[0]),values,text);
  }
});

test('Estonian written scale, abbreviated scale, and repeated amounts',()=>{
  const examples=[
    ['üheksakümmend üheksa krooni 03 senti\n(Kr. 99,03)',[99.03],'KROON'],
    ['üle nelja miljoni rubla,',[4e6],'RUBLE'],
    ['maksis viis miljonit krooni',[5e6],'KROON'],
    ['nt kuus eurot.',[6],'EUR'],
    ['orienteeruvalt 90 milj. rubla',[90e6],'RUBLE'],
    ['eelarvest 45–50 milj. rubla',[45e6,50e6],'RUBLE'],
    ['käivet 140 miljardi euroni',[140e9],'EUR'],
    ['üle poole miljoni euro',[500000],'EUR']
  ];
  for(const [text,values,currency] of examples){
    const {money}=analyzer.recognizeStructured(text,{language:'et'});
    assert.equal(money.length,1,text);
    assert.equal(money[0].currency,currency,text);
    assert.deepEqual(money[0].amounts.map((n,i)=>Number(n)*money[0].multipliers[i]),values,text);
  }
});

test('written and repeated archival amounts, ending dots and minor units',()=>{
  const rows=[
    ['tasuks 461. kr. millest','461','KROON'],
    ['üks tuhat /1050/ viiiskümmend krooni','1050','KROON'],
    ['wiiesaja tuhande (500,000) marga suuruses','500000','MARK'],
    ['wõlga 100.000 m. nende','100000','MARK'],
    ['Üüriraha mk. 7000. aastas','7000','MARK'],
    ['Tempelmaks 25 senti','0.25','CENT'],
    ['Üürihinnaga 720.- krooni\naastas','720','KROON'],
    ['ühetuhande kolmesaja\nkuuekümne (1360) krooni','1360','KROON'],
    ['seitsmekümne-\nwiie tuhande /75.000/ marga eest','75000','MARK'],
    ['1. kr 13 ööri tund','1.13','SEK'],
    ['kolmkümmend üks (31) krooni 62 senti','31.62','KROON'],
    ['24 m. 40 penni','24.40','MARK'],
    ['nelisada kolmteistkümmend (413) krooni 98 senti','413.98','KROON'],
    ['ükstuhat kuusteistkümmend\nkrooni 28 senti (Kr. 1016,28)','1016.28','KROON'],
  ];
  for(const [text,amount,code] of rows){
    const got=analyzer.detectMoneySpans(text);
    assert.deepEqual(got.map(r=>[r.amounts[0],r.currency]),[[amount,code]],text);
  }
  assert.deepEqual(analyzer.detectMoneySpans('latid on 36 m. pikad'),[]);
});

test('Finnish and Latvian gazette monetary formats',()=>{
  const fi=analyzer.detectMoneySpans('5,000 Suomen markkaa; 1,000 Suomen markkaa; 500 Suomen markkaa; 100 Suomen markkaa',{language:'fi'});
  assert.deepEqual(fi.map(x=>[x.amounts[0],x.currency_region]),[['5000','FI'],['1000','FI'],['500','FI'],['100','FI']]);
  assert.deepEqual(analyzer.detectMoneySpans('novērtēta par Ls 6800.',{language:'lv'}).map(x=>[x.currency,x.amounts[0]]),[['LATS','6800']]);
});

test('whole amounts survive historical spelling and agreeing printed repeats',()=>{
  const examples=[
    ['ükstuhat krooni (Kr. 1000)','KROON','1000'],
    ['2.000 kroo-\nnine','KROON','2000'],
    ['wiissada wiiskümmend kuus (556)\nrubla','RUBLE','556'],
    ['12 Rub 28 kop','RUBLE','12.28'],
    ['88 Rub 50 koppik','RUBLE','88.50'],
    ['43 Rub 29 koppik','RUBLE','43.29'],
  ];
  for(const [surface,code,amount] of examples){
    const text='📄 '+surface+' korjatud';
    const rows=analyzer.detectMoneySpans(text);
    assert.deepEqual(rows.map(row=>[[...text].slice(row.start,row.end).join(''),row.currency,row.amounts[0]]),
      [[surface,code,amount]],surface);
  }
  assert.deepEqual(analyzer.detectMoneySpans('ükstuhat krooni (Kr. 1200)').map(row=>row.amounts[0]),['1000','1200']);
});

test('historical denominations, subunits and ranges retain the source span',()=>{
  const examples=[
    ['liitrihinnaks -- 25 m.','25 m.','MARK',[25]],
    ['rahatrahwiga kuni 10.000 mar-\ngani','10.000 mar-\ngani','MARK',[10000]],
    ['200—5000 mar-\ngalise','200—5000 mar-\ngalise','MARK',[200,5000]],
    ['500 mar-\ngast kuni 3.000 margani otsekoheste','500 mar-\ngast kuni 3.000 margani','MARK',[500,3000]],
    ['79 m.\n10 p.','79 m.\n10 p.','MARK',[79.1]],
    ['1 m. Soome hõberaha','1 m.','MARK',[1]],
    ['2 Poola ¾ rub. hõberaha','¾ rub.','RUBLE',[.75]],
    ['15 kop.','15 kop.','RUBLE',[.15]],
    ['½ kop.','½ kop.','RUBLE',[.005]],
    ['30 rub. 75 kop.','30 rub. 75 kop.','RUBLE',[30.75]],
    ['1 rubla 5 kop. Wene','1 rubla 5 kop.','RUBLE',[1.05]],
    ['93 Rootsi ööri','93 Rootsi ööri','SEK',[.93]],
    ['2 sch. Inglise hõberaha','2 sch.','X-GBP-LSD',[2/20]],
    ['1 sch. 8 d. Inglise waskraha','1 sch. 8 d.','X-GBP-LSD',[(1+8/12)/20]],
    ['2½ Inglise waskraha à ½ d.','½ d.','X-GBP-LSD',[.5/240]],
    ['12 lati 50 santīmu','12 lati 50 santīmu','LATS',[12.5]],
  ];
  for(const [text,surface,code,amount] of examples){
    const source='📄 '+text;
    assert.deepEqual(analyzer.detectMoneySpans(source).map(row=>[[...source].slice(row.start,row.end).join(''),row.currency,row.amounts.map(Number)]),
      [[surface,code,amount]],text);
  }
  assert.deepEqual(analyzer.detectMoneySpans('pikkus 20 m.; 2 d.; 1 Inglise Viktoria hõberaha sch.'),[]);
});

test('recognise Finnish archival price notation without applying it to other languages',()=>{
  const text='palkkaa 10,800: mk., ikäkorotaksia 500: mk.';
  const {money}=analyzer.recognizeStructured(text,{language:'fi'});
  assert.deepEqual(money.map(r=>[r.amounts[0],r.currency_region]),[['10800','FI'],['500','FI']]);
  assert.deepEqual(analyzer.recognizeStructured(text,{language:'et'}).money,[]);
});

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
    assert.equal(money.length,7);
    assert.deepEqual(money.flatMap(row=>row.amounts),['50','100','200','500','1000','5000',tail.replace('.','')]);
    assert.equal([...text].slice(money[0].start,money.at(-1).end).join(''),text.slice(3));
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
