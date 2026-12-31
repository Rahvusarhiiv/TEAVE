// TEAVE model-free browser extraction. A host supplies the phone parser;
// no source text or identifiers ever leave this module.
// Standalone wheel module: mirror _spacing.py without changing UTF-16 or
// code-point positions. Keep line/paragraph breaks and tabs distinct.
const matchingText=text=>text.replace(/[\u00a0\u1680\u2000-\u200a\u202f\u205f\u3000]/gu,' ');

export function paymentCardNetworks(value) {
  value=matchingText(value);
  if(!/^[0-9](?:[ -]?[0-9]){11,18}$/.test(value))return [];
  const digits=value.replace(/[ -]/g,''),n=digits.length;
  const sum=[...digits].reverse().reduce((total,raw,i)=>{
    const digit=Number(raw);return total+(i%2?digit*2-(digit>=5?9:0):digit);
  },0);
  if(sum%10||/^([0-9])\1+$/.test(digits))return [];
  const [a,b,c,d]=[2,3,4,6].map(k=>Number(digits.slice(0,k))),between=(x,lo,hi)=>lo<=x&&x<=hi;
  const networks=[];
  if(digits[0]==='4'&&[13,16,19].includes(n))networks.push('Visa');
  if(n===16&&(between(a,51,55)||between(c,2221,2720)))networks.push('Mastercard');
  if(n===15&&[34,37].includes(a))networks.push('American Express');
  if(n>=16&&(c===6011||a===65||between(b,644,649)||between(d,622126,622925)))networks.push('Discover');
  if(n>=16&&a===62)networks.push('UnionPay');
  if(n>=16&&between(c,3528,3589))networks.push('JCB');
  if(!networks.length&&[5018,5020,5038,5612,5893,6304,6390,6759,6761,6762,6763].includes(c))networks.push('Maestro');
  return networks;
}

export function paymentCardSpans(text){
  return cardMatches(matchingText(text));
}

function cardMatches(text){
  return [...text.matchAll(/(?<![\p{L}\p{N}_]|\d[ -])[2-6](?:[ -]?\d){11,18}(?![\p{L}\p{N}_]|[ -]\d)/gu)]
    .flatMap(match=>{
      const networks=paymentCardNetworks(match[0]);
      return networks.length?[{start:match.index,end:match.index+match[0].length,kind:'CREDIT_CARD',validation:'checksum',source:'local-pattern',networks}]:[];
    });
}

export function createStructuredAnalyzer(parsePhoneNumberFromString) {
  if(typeof parsePhoneNumberFromString!=='function')throw new TypeError('TEAVE needs a libphonenumber-compatible parser');

  const CURRENCY_FAMILIES={DOLLAR:['USD','CAD','AUD','NZD','SGD','HKD'],KROON:['EEK','SEK','NOK','DKK','ISK'],RUBLE:['RUB','RUR','SUR','BYN','BYR'],MARK:['DEM','FIM','BAM'],
    FRANK:['FRF','CHF','BEF','LUF','XAF','XOF']};
  const EXPLICIT_CURRENCIES=['EUR','GBP',...new Set(Object.values(CURRENCY_FAMILIES).flat())];

  // Restricted OCR repairs for local token grammars only. Never edit the source.
  // Project repaired UTF-16 matches back to original Unicode-codepoint spans.
  function lexicalShadow(source,rules=[]) {
    let text=source,starts=[],ends=[],point=0;
    for(const char of source){for(let i=0;i<char.length;i++){starts.push(point);ends.push(point+1);}point++;}
    for(const {pattern,edit} of rules) {
      const pieces=[],nextStarts=[],nextEnds=[];let cursor=0;
      const copy=(from,to)=>{pieces.push(text.slice(from,to));for(let i=from;i<to;i++){nextStarts.push(starts[i]);nextEnds.push(ends[i]);}};
      for(const match of text.matchAll(new RegExp(pattern.source,pattern.flags))) {
        const change=edit(match),start=match.index+(change.offset||0),end=start+change.length;
        if(start<cursor)continue;copy(cursor,start);pieces.push(change.value);
        for(let i=0;i<change.value.length;i++){nextStarts.push(starts[start]);nextEnds.push(ends[end-1]);}cursor=end;
      }
      copy(cursor,text.length);text=pieces.join('');starts=nextStarts;ends=nextEnds;
    }
    return {text,project(start,end){return {start:starts[start],end:ends[end-1]};}};
  }

  const moneyRepairs=[
    {pattern:/(?<=\p{L})-{1,2}[ \t]*\r?\n[ \t]*(?=\p{L})/gu,edit:m=>({length:m[0].length,value:''})},
    {pattern:/(?<=\d)[ \t]*\r?\n[ \t]*(?=\d{3}(?!\d))/g,edit:m=>({length:m[0].length,value:' '})},
    {pattern:/(?<!:\d[,.])(?<!:\d{2}[,.])(?<=\d[,.])[ \t]+(?=\d{1,2}(?!\d|[.,]\d))/g,edit:m=>({length:m[0].length,value:''})},
  ];
  const domainRepairs=[
    // Drop a discretionary host hyphen; preserve path separators and slugs.
    {pattern:/\b(?:https?:\/\/|www\.)[\p{L}\p{N}.-]*(-[ \t]*\r?\n[ \t]*)(?=[\p{L}\p{N}-]+\.)/giu,
      edit:m=>({offset:m[0].length-m[1].length,length:m[1].length,value:''})},
    {pattern:/\b(?:(?:https?:\/\/)?www\.|(?:https?:\/\/|www\.)[^\s<>"]{1,2048}[-/])([ \t]*\r?\n[ \t]*)(?=[\p{L}\p{N}])/giu,
      edit:m=>({offset:m[0].length-m[1].length,length:m[1].length,value:''})},
    {pattern:/(?:https?:\/\/|www\.)[\p{L}\p{N}.-]{1,253}\.([ \t]*\r?\n[ \t]*)(?:ee|fi|lv|ru|com|org|net|eu|edu|gov|io|uk|de|fr|se|no)(?![\p{L}\p{N}-])/giu,
      edit:m=>({offset:m[0].indexOf(m[1]),length:m[1].length,value:''})},
  ];


  const PHONE_PREFIX=/(?<![\p{L}\p{N}])(?:(?:[\p{L}]{2,36})?telefon(?:inumber|il)?|tel|telephone|phone|mobile|mobiil|mob|puhelin(?:numero)?|tālrunis|telefons|телефон|мобильный)(?:[ \t]+(?:nr\.?|number|nro))?[ \t:,.=-]{0,8}$/iu;
  const LOCAL_EXCHANGE=/(?<!\p{L})(?:[Tt]elefon(?:il|inumber)?|[Tt]el\.?|[Pp]hone|[Pp]uhelin)\s*:[ \t]*(?:\p{Lu}[\p{L}'’-]*[ \t]+){1,3}(\d{4,6})(?![\p{L}\d]|[.,/\-]\d)/gu;
  const countryForLanguage=language=>({et:'EE',fi:'FI',lv:'LV',ru:'RU'}[language]||'EE');
  // Eesti numeratsiooniplaan, 01.05.2025. Structure only: no allocation/owner
  // verification and no checksum. Seven-digit mobile ranges are §20 exceptions.
  const eeOrdinary=/^(?:(?:3[23589]|4[3-8]|6\d|7[1-9]|88)\d{5}|40\d{6}|(?:5\d|8[1-4])\d{6}|(?:50|52)\d{5}|(?:51[0-8]|55[0-4]|55[78])\d{4}|(?:5195|564[0-4]|565[1-589])\d{3}|70[0-2]\d{5}|8000\d{6}|8001\d{4}|800[2-9]\d{3}|900\d{4})$/;
  function normalisePhone(value,country='EE',{allowShort=false}={}) {
    const raw=matchingText(String(value||'')).trim();if(!/^[+\d ()-]+$/.test(raw))return null;
    const digits=raw.replace(/\D/g,'');if(!digits||digits.length>17)return null;
    const international=raw.startsWith('+')||raw.startsWith('00');
    if(!international&&country==='EE'&&allowShort&&/^(?:116\d{3}|1\d{2,4})$/.test(digits))
      return {normalised_phone:digits,phone_country:'EE',phone_type:'short-service',validation:'national-service-format'};
    const text=raw.replace(/^00/,'+');
    try {
      const parsed=parsePhoneNumberFromString(text,{defaultCountry:country,extract:false});
      if(!parsed||parsed.number.length-1>15||!parsed.countryCallingCode)return null;
      if(parsed.countryCallingCode==='372') {
        if(!eeOrdinary.test(parsed.nationalNumber)&&!(parsed.nationalNumber.length===12&&parsed.isValid()))return null;
        if(!international&&digits!==parsed.nationalNumber)return null;
      }else if(!parsed.isValid())return null;
      return {normalised_phone:parsed.number,phone_country:parsed.country||'',phone_type:parsed.getType()||'telephone',validation:'numbering-plan-format'};
    }catch{return null;}
  }

  function phoneCandidates(text,country='EE') {
    const output=[];
    const scan=(regex,international)=>{for(const match of text.matchAll(regex)) {
      const before=text.slice(Math.max(0,match.index-65),match.index),marker=PHONE_PREFIX.exec(before);
      // The end of a word wrapped by OCR (e.g. aasta-\ntel) is not a label.
      const labelled=Boolean(marker&&!/\p{L}-[ \t]*\r?\n[ \t]*$/u.test(before.slice(0,marker.index)));
      if(!international&&!labelled)continue;
      const checked=normalisePhone(match[0],country,{allowShort:labelled});
      if(checked)output.push({start:match.index,end:match.index+match[0].length,kind:'PHONE_NUMBER',source:'local-phone-plan',...checked});
    }};
    scan(/(?<![\p{L}\p{N}])(?:\+|00)\d(?:[ ()-]{0,3}\d){5,16}(?![\p{L}\p{N}]|[ ()-]{0,3}\d)/gu,true);
    scan(/(?<![\p{L}\p{N}])\d(?:[ ()-]{0,3}\d){2,11}(?![\p{L}\p{N}]|[ ()-]{0,3}\d)/gu,false);
    for(const match of text.matchAll(LOCAL_EXCHANGE)){
      const end=match.index+match[0].length,start=end-match[1].length;
      if(!output.some(s=>s.start<end&&start<s.end))output.push({start,end,kind:'PHONE_NUMBER',
        source:'local-phone-exchange',normalised_phone:match[1],phone_type:'historical-local',validation:'labelled-local-exchange'});
    }
    return output;
  }

  // Vero's 2023 control-character specification. Checks do not verify issuance,
  // ownership or registry status. All processing stays on the user's device.
  const controls='0123456789ABCDEFHJKLMNPRSTUVWXY';
  function finnishPersonalCodeInfo(value) {
    const code=String(value||'').toUpperCase(),m=code.match(/^(\d{2})(\d{2})(\d{2})([+\-YXWVUABCDEF])(\d{3})([0-9A-Z])$/);
    if(!m)return null;
    const [,dd,mm,yy,century,individual,check]=m,year=(century==='+'?1800:'-YXWVU'.includes(century)?1900:2000)+Number(yy);
    const date=new Date(Date.UTC(year,Number(mm)-1,Number(dd)));
    if(date.getUTCFullYear()!==year||date.getUTCMonth()!==Number(mm)-1||date.getUTCDate()!==Number(dd)||Number(individual)<2)return null;
    if(controls[Number(dd+mm+yy+individual)%31]!==check)return null;
    return {birth:`${year}-${mm}-${dd}`,sex:Number(individual)%2?'Male':'Female'};
  }
  function validFinnishBusinessCode(value) {
    const m=String(value||'').match(/^(\d{7})-(\d)$/);if(!m||/^0+$/.test(m[1]))return false;
    const mod=[7,9,10,5,8,4,2].reduce((sum,w,i)=>sum+w*Number(m[1][i]),0)%11;
    return mod!==1&&Number(m[2])===(mod===0?0:11-mod);
  }

  const codeValue=value=>/^\d{7}-\d$/.test(String(value||'').trim())?String(value).trim():String(value||'').toUpperCase().replace(/[\s.-]/g,'');
  // UTF-16 offsets here are converted with all other pattern candidates by the
  // sensitive-span detector's single shared Unicode offset table.
  function organizationCodeCandidates(text,knownCodes=new Map()) {
    const rows=[];
    const prefix=index=>text.slice(Math.max(0,index-65),index);
    const reg=/(?:re[g6](?:istri)?[. -]*(?:nr\.?|kood)|registrikood|registration\s+(?:number|no\.?)|registry\s+code|reģistrācijas\s+(?:numurs|nr\.?)|rekisterinumero|регистрационн\p{L}*\s+номер)[\s:=.-]{0,8}$/iu;
    const eori=/EORI(?:[ \t]+(?:number|nr\.?|numurs|numero|номер))?[\s:=-]{0,8}$/iu;
    const tax=/(?:tax[ \t]*(?:id|code)|maksukohustuslase[ \t]+(?:kood|registrikood))[\s:=-]{0,8}$/iu;
    for(const match of text.matchAll(/(?<![\p{L}\p{N}])\d{7}-\d(?![\p{L}\p{N}])/gu)){
      const code=match[0],valid=validFinnishBusinessCode(code);
      if(valid||/(?:Y-tunnus|Business ID)[\s:]*$/iu.test(prefix(match.index)))rows.push({start:match.index,end:match.index+code.length,kind:'FI_BUSINESS_CODE',code,validation:valid?'checksum':'possible-identifier',source:'local-organization-code'});
    }
    for(const match of text.matchAll(/(?<![\p{L}\p{N}])(?:EE[ \t]*\d{8,11}|A\d{10}|\d{8})(?!\d)/giu)) {
      const code=codeValue(match[0]),known=knownCodes.get(code),before=prefix(match.index);
      const after=text.slice(match.index+match[0].length,match.index+match[0].length+45);
      const vatSuffix=/^[ \t]*(?:KMKR\b|käibemaksukohustuslase\b|VAT[ \t]+(?:number|no)\b)/iu.test(after);
      const registrySuffix=/^[ \t]*(?:registrikood|registration[ \t]+(?:number|no)|registry[ \t]+code)\b/iu.test(after);
      if(/^[\p{L}\p{N}]/u.test(after)&&!(vatSuffix&&/^EE\d{9}$/.test(code)||registrySuffix&&/^\d{8}$/.test(code)))continue;
      let kind=known?.[0]?.kind;
      if(kind==='REGISTRY_CODE'&&!reg.test(before)&&PHONE_PREFIX.test(before))continue;
      if(!kind)kind=eori.test(before)&&/^EE(?:\d{8}|\d{11})$/.test(code)?'EORI_CODE':/^EE\d{9}$/.test(code)?'VAT_CODE':(reg.test(before)||registrySuffix)&&/^\d{8}$/.test(code)?'REGISTRY_CODE':tax.test(before)&&/^A\d{10}$/.test(code)?'TAX_CODE':null;
      if(kind)rows.push({start:match.index,end:match.index+match[0].length,kind,code,
        validation:known?'accepted-source-code-agreement':kind==='VAT_CODE'?'country-and-length':'labelled-identifier',source:'local-organization-code'});
    }
    return rows;
  }

  // Explicit currency + amount grammar, not arbitrary numeric sequences. Values
  // retain their source currency: no exchange rates or historical currency guess.
  const currencies=[
    ['USD',String.raw`(?:USA|US|Ameerika(?:[ \t]+Ühendriikide)?)[ \t]+dollar(?:it|id|i|ites|ist|iga|ile|a|ia|in)?|US\$|USD`],
    ['EUR',String.raw`EUR|€|euro(?:t|d|des|a|a?in|ni)?|eiro|евро`],
    ['GBP',String.raw`GBP|£|(?:Suurbritannia|Inglise)[ \t]+nael(?:it|a|u|tes)?|naelsterling(?:it|id|i|tes)?|(?:British[ \t]+pounds?|pounds?[ \t]+sterling)`],
    ['EEK',String.raw`EEK|Eesti[ \t]+kroon(?:i|ides|iga)?`],
    ['SEK',String.raw`Rootsi[ \t]+kroon(?:i(?:ga|ni|des)?)?|SEK`],
    ['FIM',String.raw`FIM|Soome[ \t]+mark(?:a|ka|kaa)?`],
    ['RUBLE',String.raw`rubl(?:alise(?:st|le|ks|ga)?|alised|aline|alisi|a|ad|asid|ades|at|aa|i|u|is)|rupl(?:a|aa|an|ia)|rub(?:ļ|l)(?:i|u|os)|руб(?:\.|лей|ля|ль|лями|лях)?|r(?:ub|bl)\.?`],
    ['RUB',String.raw`RUB`],
    ['DOLLAR',String.raw`\$|dollar(?:it|id|i|ites|ist|iga|ile|a|ia|in|s)?|dolār(?:i|u|os|s)|доллар(?:ов|а|ы|у|ами)?`],
    ['KROON',String.raw`kroon(?:i(?:ne|ni|st|se|sed|des|ga)?)?|kron(?:a|or|er)|kruunu(?:a|n|ja|issa|lla|ksi)?|kr\.?`],
    ['MARK',String.raw`(?:Suomen[ \t]+)?mar(?:g(?:ani|alise(?:st|le|ga|ks)?|alised|aline|ast|ale|aga|a)|k(?:kaan|kaa|koja|ka|an|a|i|ades)?)|m(?:rg|rk|k)\.?|мар(?:ка|ки|ок)`],
    ['FRF',String.raw`Prantsuse[ \t]+frank(?:i|e|ides|idega)?|FRF`],
    ['CHF',String.raw`Šveitsi[ \t]+frank(?:i|e|ides|idega)?|CHF`],
    ['FRANK',String.raw`frank(?:i|e|ides|idega)?`],
    ['HUF',String.raw`forint(?:it|i|e|ides|iga)?|HUF`],
    ['LATS',String.raw`lats|lat(?:i|u|iem|os)|Ls`],
    ['X-GBP-LSD',String.raw`sch\.|shilling(?:s|it|i)?`],
    ['RIKSDALER',String.raw`riksdaler(?:it|i|n|ar)?`],
    ...EXPLICIT_CURRENCIES.filter(code=>!['USD','EUR','GBP','EEK','FIM','RUB','FRF','CHF'].includes(code)).map(code=>[code,code]),
  ];
  const scales=[
    [1000000000,String.raw`miljard(?:it|i|ia|in|u)?|mld\.|миллиард(?:ов|а)?|billion`],
    [1000000,String.raw`miljon(?:ini|it|i|u)?|milj\.|miljoon(?:a|aa|an|ia)|миллион(?:ов|а)?|million`],
    [1000,String.raw`tuhat(?:ta)?|tuhande(?:t)?|tūkstoš(?:i|u)?|тысяч(?:а|и)?|thousand`],
  ];
  const gap=String.raw`[ \t\u00a0\u202f]*(?:\r?\n[ \t\u00a0\u202f]*)?`;
  const fractionValues={'¼':.25,'½':.5,'¾':.75,'⅓':1/3,'⅔':2/3,'⅛':.125};
  const fraction=Object.keys(fractionValues).join('');
  const fractionalNumber=String.raw`(?:\d{1,8}[ \u00a0]?)?[${fraction}]`;
  const number=String.raw`(?:${fractionalNumber}|(?:\d{1,3}(?:[. \u00a0\u202f]\d{3})+|\d{1,3}(?:[,.][ \t]*\d{3})+|\d+)(?:[,.][ \t]*\d{1,2})?)`;
  const unit=currencies.map(([,pattern])=>`(?:${pattern})`).join('|');
  const scale=scales.map(([,pattern])=>`(?:${pattern})`).join('|');
  const currencyMatchers=currencies.map(([code,pattern])=>[code,new RegExp(`^(?:${pattern})$`,'iu')]);
  const scaleMatchers=scales.map(([value,pattern])=>[value,new RegExp(`^(?:${pattern})$`,'iu')]);
  const quantity=String.raw`(?<first>${number})(?:${gap}(?<firstScale>${scale})(?!\p{L}))?(?:${gap}(?:[–—-]|(?<=\s)kuni(?=\s))${gap}(?<last>${number})(?:${gap}(?<lastScale>${scale})(?!\p{L}))?)?`;
  const suffix=new RegExp(String.raw`(?<![\p{L}\p{N}.,:])${quantity}(?:\.[–-]?(?=\s))?${gap}(?:-(?=(?:rubl|marg)ali))?(?<currency>${unit})(?![\p{L}\p{N}])`,'giu');
  const prefix=new RegExp(String.raw`(?<![\p{L}\p{N}])(?<currency>${unit})(?!\p{L})${gap}${quantity}(?:\.[–-](?!\d))?(?![\p{L}\p{N}]|[,.][ \t]*\d)`,'giu');
  const pennyTail=new RegExp(String.raw`${gap}(?<minor>\d{1,2})${gap}(?:penn(?:i|it|in|isiä)?|p\.)(?!\p{L})`,'iyu');
  const kopeck=String.raw`(?:kopp?ik(?:at|ad|as|a)?|kop\.?|kapeik(?:as|u|ām)|коп(?:\.|еек|ейк[аиу]))`;
  const santim=String.raw`(?:sant[īi]m(?:s|i|u|iem|os)|sant\.)`;
  const kopeckTail=new RegExp(String.raw`${gap}(?<minor>\d{1,2})${gap}${kopeck}(?!\p{L})`,'iyu');
  const santimTail=new RegExp(String.raw`${gap}(?<minor>\d{1,2})${gap}${santim}(?!\p{L})`,'iyu');
  const britishPenceTail=new RegExp(String.raw`${gap}(?<minor>${fractionalNumber}|\d{1,2})${gap}d\.(?!\p{L})`,'iyu');
  const finnishColonPrice=new RegExp(String.raw`(?<![\p{L}\p{N}.,:])(?<value>${number}):[ \t]+(?<unit>mk\.)(?!\p{L})`,'giu');
  const centTail=new RegExp(String.raw`${gap}(?<minor>\d{1,2})${gap}(?<unit>senti|send(?:i|id|iga)?|s\.|ööri?)(?!\p{L})`,'iyu');
  const bareCentTail=/[ \t]+(?<minor>\d{2})(?=[ \t]*(?:[,;.!?](?!\d)|$))(?!(?:\.[ \t]*aasta))/iyu;
  const writtenAmounts=['null','üks','kaks','kolm','neli','viis','kuus','seitse','kaheksa','üheksa'];
  const spelledKroon=new RegExp(String.raw`(?<!\p{L})(?<whole>${writtenAmounts.join('|')})[ \t]+(?<currency>kroon(?:i)?)(?!\p{L})`,'giu');
  const noteValue=String.raw`(?:\d{1,3}(?:\.\d{3}){1,3}|\d{1,12})`;
  const denominations=new RegExp(String.raw`(?<![\p{L}\p{N}.,])(?<values>${noteValue}(?:\s*,\s+${noteValue}){1,30}\s+ja\s+${noteValue})\s+(?<currency>margali(?:sed|si|se(?:id|te)?)|Ida[- ]*marga\s+suuruses)(?!\p{L})`,'giu');

  function decimal(value,grouped=false) {
    const compact=value.replace(/[ \u00a0\u202f]/g,'');
    const fractional=fractionValues[compact.at(-1)];
    if(fractional)return String(Number(compact.slice(0,-1))+fractional);
    if(grouped&&/[ \u00a0\u202f]/.test(value)&&/^\d{1,3}(?:[. \u00a0\u202f]\d{3})+$/.test(value))return compact.replaceAll('.','');
    if(grouped&&/^\d{1,3}(?:\.\d{3}){1,3}$/.test(compact))return compact.replaceAll('.','');
    if(/^\d+[,.]\d{1,2}$/.test(compact))return compact.replace(',','.');
    if(/^\d+$/.test(compact))return compact;
    // A lone separator followed by three digits is locale-ambiguous. Retain
    // the surface rather than silently converting 1,234 / 1.234 to a value.
    return null;
  }
  function multiplier(value) {
    if(!value)return 1;
    return scaleMatchers.find(([,pattern])=>pattern.test(value))?.[0]??1;
  }
  const estonianUnits={üks:1,ühe:1,kaks:2,kahe:2,kaht:2,kolm:3,kolme:3,neli:4,nelja:4,viis:5,viie:5,
    kuus:6,kuue:6,seitse:7,seitsme:7,kaheksa:8,üheksa:9};
  const estonianBases=Object.keys(estonianUnits).sort((a,b)=>b.length-a.length).join('|');
  const numberWord=String.raw`(?:miljard(?:it|i)?|miljon(?:it|i)?|pool(?:e)?|tuh(?:at|ande)|sada|saja|küm(?:me|ne)|(?:${estonianBases})(?:teist(?:kümmend|kümne)?|kümmend|kümne|sada|saja|tuhat|tuhande)?)`;
  const historicWord=numberWord.replaceAll('viis','[vw]ii+s').replaceAll('viie','[vw]iie');
  const repeatSource=String.raw`(?:\(\s*\d+(?:[.,]\d+)*\s*\)|/\s*\d+(?:[.,]\d+)*\s*/)`;
  const wordGap=String.raw`[ \t\u00a0]{0,8}(?:\r?\n[ \t\u00a0]{0,8})?`;
  const betweenWords=String.raw`${wordGap}(?:(?:-|${repeatSource})${wordGap})?`;
  const writtenMoney=new RegExp(String.raw`(?<![\p{L}\p{N}])(?<head>(?:${historicWord})(?:${betweenWords}(?:${historicWord})){0,20})(?!\p{L})(?:${wordGap}(?<repeat>${repeatSource}))?${wordGap}(?<unit>kroon(?:i)?|mar(?:ka?|ga)|rubla|euro(?:t|ni)?)(?!\p{L})`,'giu');
  const implicitMagnitude=new RegExp(String.raw`(?<![\p{L}\p{N}.,:])(?<value>${number})[ \t]+(?<scale>miljon(?:ini|it|i)|miljard(?:ini|it|i)|milj\.)(?!\p{L})`,'giu');
  function writtenValue(value){
    const folded=value.toLowerCase().replace(/w/g,'v').replace(/vii+s/g,'viis').replace(new RegExp(repeatSource,'g'),'');
    const parts=folded.match(new RegExp(numberWord,'g'))||[];
    let total=0,sub=0;
    for(const word of parts){
      if(word.startsWith('pool')){sub+=.5;continue;}
      if(word.startsWith('milj')){total+=(sub||1)*(word.startsWith('miljard')?1e9:1e6);sub=0;continue;}
      const m=new RegExp(String.raw`^(${estonianBases})?(teist(?:kümmend|kümne)?|kümmend|kümne|tuhat|tuhande|sada|saja|kümme|kümne)$`).exec(word);
      if(!m){sub+=estonianUnits[word]||0;continue;}
      const n=estonianUnits[m[1]]||1;
      if(m[2].startsWith('tuh')){total+=(m[1]?n:sub||1)*1000;sub=0;}
      else if(m[2].startsWith('sa'))sub+=n*100;
      else if(m[2].startsWith('teist'))sub+=10+n;
      else sub+=n*10;
    }
    return total+sub;
  }
  function detectMoneySpans(text,{entities=[],language}={}) {
    const shadow=lexicalShadow(text,moneyRepairs),matches=[];
    for(const pattern of [suffix,prefix])for(const match of shadow.text.matchAll(new RegExp(pattern.source,pattern.flags))) {
      const g=match.groups;
      const currency=g.currency==='RUB'?'RUB':currencyMatchers.find(([,pattern])=>pattern.test(g.currency))?.[0];
      if(currency==='LATS' && /^LS\d/.test(match[0]))continue;
      const values=[g.first,...(g.last?[g.last]:[])];
      const factors=[multiplier(g.firstScale||g.lastScale),...(g.last?[multiplier(g.lastScale)]:[])];
      // A suffix already binds this currency to the preceding amount. Do not
      // steal the same sign for a longer receipt/ticket number on the next line.
      if(/^kr\.?$/i.test(g.currency)&&/(?:\bnr\.?|\bno\.?|№)\s*\d+[a-z]?\s*,\s*$/i.test(shadow.text.slice(Math.max(0,match.index-28),match.index)))continue;
      const currencyStart=match.index+(pattern===prefix?0:match[0].lastIndexOf(g.currency));
      if(Object.hasOwn(CURRENCY_FAMILIES,currency)){
        const part=shadow.project(currencyStart,currencyStart+g.currency.length);
        if(entities.some(e=>e.label==='PERSON'&&e.start<part.end&&part.start<e.end))continue;
        // Capitalised currency homonyms in a surname/given-name index are not
        // amounts. No dictionary of personal names is needed.
        if(/^\p{Lu}\p{Ll}+$/u.test(g.currency)&&(/\p{Lu}[\p{L}-]+,[ \t]*$/u.test(shadow.text.slice(Math.max(0,currencyStart-80),currencyStart))||/^[ \t]*,[ \t]*\p{Lu}\p{Ll}/u.test(shadow.text.slice(currencyStart+g.currency.length,currencyStart+g.currency.length+80))))continue;
      }
      if(pattern===prefix&&(matches.some(m=>m.currency_start===currencyStart)||/^(?:m(?:rg|rk|k)|sch)\b(?!\.)$/i.test(g.currency)))continue;
      let end=match.index+match[0].length,amounts=values.map(v=>/^Suomen\s/i.test(g.currency)&&/^\d{1,3}(?:,\d{3})+$/.test(v)
        ?v.replaceAll(',',''):decimal(v,/^(?:mar(?:ka|ga(?:ni)?)|m(?:rk|rg|k)\.?|krooni(?:ne|se))$/i.test(g.currency)||/^Suomen\s/i.test(g.currency)));
      // In "marka 49 p." the adjacent number is pennies, never marks,
      // even if the whole-unit amount is spelled out or OCR could not read it.
      if(pattern===prefix&&currency==='MARK'&&/^mar(?:ka|ga)$/i.test(g.currency)&&
          /^\d{1,2}$/.test(g.first)&&new RegExp(String.raw`^${gap}(?:penn\w*|p\.)(?!\p{L})`,'iu').test(shadow.text.slice(end,end+25)))continue;
      let resolvedCurrency=currency;
      const minorTail=['MARK','FIM'].includes(currency)?pennyTail:['RUBLE','RUB'].includes(currency)?kopeckTail:
        currency==='LATS'?santimTail:currency==='X-GBP-LSD'?britishPenceTail:/^(?:krooni?|kr\.?)$/i.test(g.currency)?centTail:null;
      if(pattern===suffix&&minorTail&&!g.last&&!g.firstScale&&/^\d{1,12}$/.test(amounts[0]??'')){
        minorTail.lastIndex=end;
        const minor=minorTail.exec(shadow.text);
        if(minor&&(currency!=='X-GBP-LSD'||Number(decimal(minor.groups.minor))<12)){
          amounts=[currency==='X-GBP-LSD'?String(Number(amounts[0])+Number(decimal(minor.groups.minor))/12)
            :`${amounts[0]}.${minor.groups.minor.padStart(2,'0')}`];end=minor.index+minor[0].length;
          if(currency==='KROON'&&/^öör/i.test(minor.groups.unit||''))resolvedCurrency='SEK';
        }
      }
      if(currency==='X-GBP-LSD')amounts=amounts.map(v=>v==null?null:String(Number(v)/20));
      matches.push({start:match.index,end,currency_start:currencyStart,kind:'MONEY',source:'local-money-pattern',
        validation:'explicit-currency',currency:resolvedCurrency,currency_text:g.currency,amounts,
        number_texts:values,multipliers:factors,...(currency==='MARK'&&language==='fi'?{currency_region:'FI'}:{})});
      if(pattern===suffix&&!g.last){
        const preceding=shadow.text.slice(Math.max(0,match.index-18),match.index);
        const earlier=/(?<![\p{L}\p{N}.,])(?<value>\d{1,3}(?:[,.]\d{1,2})?)[ \t]+ja[ \t]+$/iu.exec(preceding);
        if(earlier){
          const value=earlier.groups.value,start=match.index-(preceding.length-earlier.index);
          matches.push({start,end:start+value.length,kind:'MONEY',source:'local-money-pattern',
            validation:'shared-currency',currency,currency_text:g.currency,amounts:[decimal(value)],number_texts:[value],multipliers:[1]});
        }
      }
    }
    const historical=new RegExp(String.raw`(?<![\p{L}\p{N}.,])(?<whole>\d{1,3}(?:\.\d{3})+|\d{1,8})[ \t]*m\.(?:${pennyTail.source})?(?!\p{L}|\d)`.replace('(?<minor>','(?<pennies>'),'giu');
    const priceCue=/\b(?:alghind|hind|\p{L}*hinn(?:aks|aga)|maksis|maksab|eest|tasuks|[vw]õlga)[ \t:–—-]*$/iu;
    const minorOnly=new RegExp(String.raw`(?<![\p{L}\p{N}.,])(?<whole>(?:\d{1,6}\s+)?1\/2|\d{1,8})${gap}(?<unit>penn(?:i|it|in|isiä)?|p\.)(?!\p{L}|\d)`,'giu');
    const historicalRow=(match,amount,currency_text,currency='MARK')=>({start:match.index,end:match.index+match[0].length,
      kind:'MONEY',source:'local-money-pattern',validation:'historical-minor-unit',currency,currency_text,
      ...(currency==='MARK'&&language==='fi'?{currency_region:'FI'}:{}),
      amounts:[amount],number_texts:[match.groups.whole],multipliers:[1]});
    for(const match of shadow.text.matchAll(historical)){
      const {whole,pennies}=match.groups;
      if(pennies||priceCue.test(shadow.text.slice(Math.max(0,match.index-42),match.index))
          || /^[ \t]+(?:Soome|Saksa|Eesti)[ \t]+(?:hõbe|kuld|[vw]ask)raha\b/iu.test(shadow.text.slice(match.index+match[0].length,match.index+65)))
        matches.push(historicalRow(match,pennies?`${whole.replaceAll('.','')}.${pennies.padStart(2,'0')}`:whole.replaceAll('.',''),'m.'));
    }
    for(const [code,spelling,divisor] of [
      ['RUBLE',kopeck,100],['LATS',santim,100],['SEK',String.raw`(?:(?:Rootsi[ \t]+)?ööri?|öre)`,100],['X-GBP-LSD',String.raw`d\.`,240],
      ['CENT',String.raw`senti|send(?:i|id|iga)`,100],
    ]){
      const pattern=new RegExp(String.raw`(?<![\p{L}\p{N}.,:])(?<whole>${number})${gap}(?<unit>${spelling})(?![\p{L}\d])`,'giu');
      for(const match of shadow.text.matchAll(pattern)){
        if(code==='X-GBP-LSD'&&!/\bInglise\b[^;.!?\n]{0,48}(?:raha|[–-])[^;.!?\n]{0,8}$/iu.test(shadow.text.slice(Math.max(0,match.index-80),match.index)))continue;
        if(matches.some(row=>row.start<=match.index&&row.end>=match.index+match[0].length))continue;
        const amount=decimal(match.groups.whole);
        if(amount!==null)matches.push(historicalRow(match,String(Number(amount)/divisor),match.groups.unit,code));
      }
    }
    if(language==='et'||!language)for(const match of shadow.text.matchAll(writtenMoney)){
      const {head,repeat,unit}=match.groups,whole=writtenValue(head);
      if(!whole)continue;
      const witness=repeat||head.match(new RegExp(repeatSource))?.[0];
      if(witness&&Number(witness.replace(/\D/g,''))!==whole)continue;
      const currency=/^kroo/i.test(unit)?'KROON':/^rub/i.test(unit)?'RUBLE':/^euro/i.test(unit)?'EUR':'MARK';
      const tail=['KROON','EUR'].includes(currency)?centTail:currency==='RUBLE'?kopeckTail:pennyTail;
      let end=match.index+match[0].length,amount=String(whole);
      tail.lastIndex=end;
      const minor=tail.exec(shadow.text);
      if(minor){
        end=minor.index+minor[0].length;amount+=`.${minor.groups.minor.padStart(2,'0')}`;
      }
      const printed=/^[ \t]*(?:\r?\n[ \t]*)?\([ \t]*(kr\.?|mk\.|rub\.?)\s+(\d+(?:[,.]\d{1,2})?)[ \t]*\)/iu.exec(shadow.text.slice(end,end+50));
      const sameUnit=printed&&/^(?:kr|mk|rub)/i.exec(printed[1])[0].toLowerCase()===({KROON:'kr',MARK:'mk',RUBLE:'rub'})[currency];
      if(sameUnit&&Number(printed[2].replace(',','.'))===Number(amount))end+=printed[0].length;
      let start=match.index;
      const before=shadow.text.slice(Math.max(0,start-96),start);
      const parenthetical=/\(\s*$/u.exec(before);
      const after=/^\s*\)/u.exec(shadow.text.slice(end,end+16));
      if(parenthetical&&after){
        const opening=start-(before.length-parenthetical.index);
        const repeated=matches.findLast(row=>row.currency===currency&&row.end<=opening&&
          opening-row.end<=14&&/^[\s.\u2013\u2014-]*$/u.test(shadow.text.slice(row.end,opening))&&
          row.amounts.length===1&&Number(row.amounts[0])*row.multipliers[0]===Number(amount));
        if(repeated){start=repeated.start;end+=after[0].length;}
        else{
          const ledger=/(?<![\p{L}\p{N}.,])(?<whole>\d{1,3}(?:\.\d{3}){1,3})[ \t]+(?<minor>\d{2})\s*\(\s*$/u.exec(before);
          if(ledger&&Number(`${ledger.groups.whole.replaceAll('.','')}.${ledger.groups.minor}`)===Number(amount)){
            start-=before.length-ledger.index;end+=after[0].length;
          }
        }
      }
      matches.push({...historicalRow(match,amount,unit,currency),start,end,number_texts:[head],validation:'written-currency-amount'});
    }
    if(language==='fi')for(const match of shadow.text.matchAll(finnishColonPrice)){
      const {value,unit}=match.groups;
      const amount=/^\d{1,3}(?:,\d{3})+$/.test(value)?value.replaceAll(',',''):decimal(value);
      if(amount!==null)matches.push({...historicalRow(match,amount,unit),number_texts:[value]});
    }
    const historicalRange=new RegExp(String.raw`(?<![\p{L}\p{N}.,:])(?<a>${number})${gap}margast(?=\s)${gap}kuni(?=\s)${gap}(?<b>${number})${gap}(?<unit>margani)(?!\p{L})`,'giu');
    for(const match of shadow.text.matchAll(historicalRange)){
      const {a,b,unit}=match.groups,low=decimal(a,true),high=decimal(b,true);
      if(low!==null&&high!==null&&Number(low)<=Number(high))matches.push({
        ...historicalRow(match,low,unit),validation:'explicit-currency',amounts:[low,high],number_texts:[a,b],multipliers:[1,1],
      });
    }
    for(const match of shadow.text.matchAll(minorOnly)){
      if(match.groups.unit.toLowerCase()==='p.'&&!priceCue.test(shadow.text.slice(Math.max(0,match.index-42),match.index)))continue;
      if(matches.some(row=>row.start<=match.index&&row.end>=match.index+match[0].length))continue;
      if(match.groups.whole.endsWith('1/2')){
        const units=Number(match.groups.whole.slice(0,-3))+.5;
        matches.push(historicalRow(match,String(units/100),match.groups.unit));continue;
      }
      const digits=match.groups.whole.padStart(3,'0');
      matches.push(historicalRow(match,`${Number(digits.slice(0,-2))}.${digits.slice(-2)}`,match.groups.unit));
    }
    for(const match of shadow.text.matchAll(spelledKroon)){
      const {whole,currency}=match.groups;
      const boundary=match.index+match[0].length;
      centTail.lastIndex=bareCentTail.lastIndex=boundary;
      const minor=centTail.exec(shadow.text)||bareCentTail.exec(shadow.text);
      if(!minor)continue;
      const value=`${writtenAmounts.indexOf(whole.toLowerCase())}.${minor.groups.minor.padStart(2,'0')}`;
      matches.push({start:match.index,end:minor.index+minor[0].length,currency_start:boundary-currency.length,
        kind:'MONEY',source:'local-money-pattern',validation:'explicit-currency',currency:'KROON',
        currency_text:currency,amounts:[value],number_texts:[value],multipliers:[1]});
    }
    for(const match of shadow.text.matchAll(denominations)){
      const numbers=[...match.groups.values.matchAll(new RegExp(noteValue,'g'))];
      for(const token of numbers){
        const start=match.index+token.index;
        matches.push({start,end:token===numbers.at(-1)?match.index+match[0].length:start+token[0].length,
          kind:'MONEY',source:'local-money-pattern',validation:'listed-denominations',currency:'MARK',
          currency_text:match.groups.currency, amounts:[token[0].replaceAll('.','')],number_texts:[token[0]],multipliers:[1]});
      }
    }
    if(language==='et'){
      const explicit=[...matches].filter(row=>row.validation==='explicit-currency');
      const shared=(match,value,code,unit,mult=1)=>{
        const amount=decimal(value);
        if(amount!==null)matches.push({start:match.index,end:match.index+match[0].length,kind:'MONEY',
          source:'local-money-pattern',validation:'shared-currency',currency:code,currency_text:unit,
          amounts:[amount],multipliers:[mult],number_texts:[value]});
      };
      const alternative=new RegExp(String.raw`(?<![\p{L}\p{N}.,:])(?<value>${number})(?:,\s+|\s+või\s+)$`,'iu');
      for(const row of explicit){
        if(row.amounts.length!==1)continue;
        // Walk back only from an explicit final currency and an alternative
        // conjunction, so ordinary comma-separated figures stay untouched.
        let boundary=row.start;
        if(/\s+või\s+$/iu.test(shadow.text.slice(Math.max(0,boundary-16),boundary))){
          for(let n=0;n<30;n++){
            const prior=alternative.exec(shadow.text.slice(Math.max(0,boundary-64),boundary));
            if(!prior)break;
            boundary-=prior[0].length;
            const value=prior.groups.value;
            shared({index:boundary,0:value},value,row.currency,row.currency_text,row.multipliers[0]);
          }
        }
        const tail=shadow.text.slice(row.end,row.end+140);
        for(const m of tail.matchAll(implicitMagnitude)){
          if(!/^(?:[^.!?\n]{0,20},[^.!?\n]{0,85}|[ \t]*\))$/u.test(tail.slice(0,m.index))||
             !/\b(?:millest|maksti|jõudis|laekus)\b/i.test(tail.slice(0,m.index)))continue;
          if(!explicit.some(r=>r.start<row.end+m.index+m[0].length&&row.end+m.index<r.end))
            shared({...m,index:row.end+m.index,0:m[0]},m.groups.value,row.currency,row.currency_text,multiplier(m.groups.scale));
          break;
        }
        const start=Math.max(0,row.start-125),head=shadow.text.slice(start,row.start);
        const rates=/(?<value>\d{1,5})(?<gap>[ \t]+ja[ \t]+(?:[\p{L}-]+[ \t]+)?|,[ \t]+(?:[\p{L}-]+[ \t]+){1,2}|-lt[ \t]+)$/iu.exec(head);
        if(rates&&(rates.groups.gap.trim()==='-lt'||/\b(?:hind|maksis|kuupilet|toas)\b/i.test(head))){
          let offset=start+rates.index;
          shared({index:offset,0:rates.groups.value+(rates.groups.gap.trim()==='-lt'?'-lt':'')},rates.groups.value,row.currency,row.currency_text);
          const previous=/(?<value>\d{1,5}),[ \t]+[\p{L}-]+[ \t]*$/iu.exec(shadow.text.slice(start,offset));
          if(previous&&/\bmaksis\b/i.test(head))
            shared({index:start+previous.index,0:previous.groups.value},previous.groups.value,row.currency,row.currency_text);
        }
      }
      // Elliptical paired amounts with a shared currency after parentheses.
      const pair=new RegExp(String.raw`(?<![\p{L}\p{N}.,:])(?<a>${number})[ \t]+(?<scale>${scale})[ \t]*\([^\n()]{1,65}?[ \t]+(?<b>${number})[ \t]+\k<scale>\)[ \t]+(?<unit>${unit})(?!\p{L})`,'giu');
      for(const m of shadow.text.matchAll(pair)){
        const code=currencyMatchers.find(([,p])=>p.test(m.groups.unit))?.[0];
        if(!code)continue;
        const a=m.groups.a+' '+m.groups.scale,b=m.groups.b+' '+m.groups.scale;
        const second=m[0].lastIndexOf(b);
        if(second<=0)continue;
        shared({index:m.index,0:a},m.groups.a,code,m.groups.unit,multiplier(m.groups.scale));
        shared({index:m.index+second,0:b},m.groups.b,code,m.groups.unit,multiplier(m.groups.scale));
      }
    }
    // Prefix/suffix grammars can overlap; one longest source occurrence wins.
    const accepted=[];
    for(const match of matches.sort((a,b)=>a.start-b.start||b.end-a.end||
        Number(b.validation==='listed-denominations')-Number(a.validation==='listed-denominations'))) {
      const previous=accepted.at(-1);
      if(previous&&previous.end>match.start) {
        if(match.end-match.start>previous.end-previous.start)accepted[accepted.length-1]=match;
      }else accepted.push(match);
    }
    return accepted.sort((a,b)=>a.start-b.start).map(span=>({...span,...shadow.project(span.start,span.end)}));
  }

  // Local, model-free MASKING candidates. These are not identity facts, verified
  // owners, or public-search terms. No network requests or persistent storage.
  // All public offsets use Unicode code points, like the Python document spans.
  const ibanLengths={AL:28,AD:24,AT:20,AZ:28,BH:22,BE:16,BA:20,BR:29,BG:22,CR:22,HR:21,CY:28,CZ:24,DK:18,DO:28,EE:20,FO:18,FI:18,FR:27,GE:22,DE:22,GI:23,GR:27,GL:18,GT:28,HU:28,IS:26,IE:22,IL:23,IT:27,JO:30,KZ:20,XK:20,KW:30,LV:21,LB:28,LI:21,LT:20,LU:20,MT:31,MR:27,MU:30,MC:27,MD:24,ME:22,NL:18,MK:19,NO:15,PK:24,PS:29,PL:28,PT:25,QA:29,RO:24,LC:32,SM:27,ST:25,SA:24,RS:22,SC:31,SK:24,SI:19,ES:24,SE:24,CH:21,TL:23,TN:24,TR:26,UA:29,AE:23,GB:22,VA:22,VG:24};
  const ibanPattern=new RegExp(`\\b(?:${Object.entries(ibanLengths).map(([country,length])=>`${country}\\d{2}(?:[ \\t]?[A-Z0-9]){${length-4}}`).join('|')})(?![A-Z0-9])`,'gi');
  const contexts={
    car:/\b(?:auto|auton|sõiduk|numbrimärk|registration|vehicle|car|rekisteri|automašīn|numurzīm)\p{L}*|автомобил|машин|номер[ау]?\s/iu,
    document:/\b(?:pass|passport|dokument|document|isikutunnistus|id[- ]?kaart|identity|henkilö|pase|dokuments)\p{L}*|паспорт|документ/iu,
    card:/\b(?:card|credit|kaart|krediit|kortti|maksukort|karte|kartes)\p{L}*|карт[аыу]|кредитн/iu,
  };

  function luhn(value) {
    const digits=matchingText(value).replace(/[ -]/g,'');
    if(!/^\d{12,19}$/.test(digits)||/^([0-9])\1+$/.test(digits))return false;
    let sum=0;
    for(let i=digits.length-1,alternate=false;i>=0;i--,alternate=!alternate) {
      let n=Number(digits[i]);if(alternate){n*=2;if(n>9)n-=9;}sum+=n;
    }
    return sum%10===0;
  }
  function validIban(value) {
    const compact=matchingText(value).replace(/[ \t]/g,'').toUpperCase();
    if(!/^[A-Z]{2}\d{2}[A-Z0-9]+$/.test(compact)||compact.length!==ibanLengths[compact.slice(0,2)])return false;
    let mod=0;
    for(const char of compact.slice(4)+compact.slice(0,4))for(const digit of /[A-Z]/.test(char)?String(char.charCodeAt(0)-55):char)mod=(mod*10+Number(digit))%97;
    return mod===1;
  }
  function personalCodeChecks(value) {
    if(!/^[1-6]\d{10}$/.test(value))return {checksum:false,calendar:false};
    const digits=Array.from(value,Number), century=1700+Math.ceil(digits[0]/2)*100;
    const year=century+Number(value.slice(1,3)),month=Number(value.slice(3,5)),day=Number(value.slice(5,7));
    const date=new Date(Date.UTC(year,month-1,day));
    const calendar=date.getUTCFullYear()===year&&date.getUTCMonth()===month-1&&date.getUTCDate()===day;
    const weighted=weights=>weights.reduce((sum,w,i)=>sum+w*digits[i],0)%11;
    let check=weighted([1,2,3,4,5,6,7,8,9,1]);
    if(check===10)check=weighted([3,4,5,6,7,8,9,1,2,3]);
    if(check===10)check=0;
    return {checksum:check===digits[10],calendar};
  }
  function ipAddress(value) {
    if(value.includes(':')) {
      try{return new URL(`http://[${value}]/`).hostname.startsWith('[');}catch{return false;}
    }
    return /^(?:\d{1,3}\.){3}\d{1,3}$/.test(value)&&value.split('.').every(n=>Number(n)<=255&&(n==='0'||!n.startsWith('0')));
  }
  const trimURL=value=>value.replace(/[.,;:!?]+$/u,'').replace(/[)\]}]+$/u,tail=>{
    // Keep balanced URL parentheses; remove prose closing punctuation only.
    let result=tail;
    for(const [open,close] of [['(',')'],['[',']'],['{','}']]) {
      const excess=value.split(close).length-value.split(open).length;
      for(let i=0;i<excess;i++)result=result.replace(close,'');
    }
    return result;
  });

  function detectSensitiveSpans(text,{denylist=[],organizationCodes=new Map(),phoneCountry='EE'}={}) {
    const raw=[];
    const add=(start,end,kind,validation='syntax')=>{if(start<end)raw.push({start,end,kind,validation,source:'local-pattern'});};
    function scan(pattern,kind,check=()=>true) {
      // Re-create regexes: a shared global lastIndex must not leak between scans.
      for(const match of text.matchAll(new RegExp(pattern.source,pattern.flags))) {
        const status=check(match[0],match.index);
        if(status)add(match.index,match.index+match[0].length,kind,typeof status==='string'?status:'syntax');
      }
    }
    const context=(kind,start,length)=>contexts[kind].test(text.slice(Math.max(0,start-45),start+length+25));
    const books=[];
    for(const match of text.matchAll(/(?<![\p{L}\p{N}_])(?:(ISBN(?:[- ](?:10|13))?)[ \t]*:?[ \t]*)?(97[89](?:[ \t-]?\d){10}|(?:\d[ \t-]?){9}[\dX])(?![\p{L}\p{N}_]|[- ]?\d)/giu)){
      const value=match[2].replace(/[ \t-]/g,'').toUpperCase(),end=match.index+match[0].length,start=end-match[2].length;
      const valid=value.length===13?[...value].reduce((sum,d,i)=>sum+Number(d)*(i%2?3:1),0)%10===0:
        (match[1]||match[2].includes('-'))&&[...value].reduce((sum,d,i)=>sum+(d==='X'?10:Number(d))*(10-i),0)%11===0;
      if(valid)books.push({start,end,kind:'ISBN',validation:'isbn-'+value.length+'-checksum',source:'local-pattern'});
    }
    scan(/(?<![\p{L}\p{N}._%+-])[\p{L}\p{N}._%+-]+@[\p{L}\p{N}](?:[\p{L}\p{N}.-]{0,251}[\p{L}\p{N}])?\.[\p{L}]{2,63}(?![\p{L}\p{N}-])/gu,'EMAIL_ADDRESS');
    const urlShadow=lexicalShadow(text,domainRepairs);
    const addURL=(start,value)=>{const projected=urlShadow.project(start,start+value.length);
      // Existing raw candidates use UTF-16 offsets. A URL's projected CP span
      // is marked explicitly and bypasses the final shared conversion.
      raw.push({...projected,kind:'URL',validation:'syntax',source:'local-pattern',normalized_url:value,codepoint_offsets:true});};
    for(const match of urlShadow.text.matchAll(/\b(?:https?:\/\/|www\.)[^\s<>"\u0000-\u001f]+/giu)) {
      const value=trimURL(match[0]);
      try{const url=new URL(value.startsWith('www.')?'https://'+value:value);if(url.hostname)addURL(match.index,value);}catch{}
    }
    // Bare domains: an explicit public-looking suffix, not common file types.
    for(const match of urlShadow.text.matchAll(/(?<![\p{L}\p{N}@._-])(?:[\p{L}\p{N}](?:[\p{L}\p{N}-]{0,61}[\p{L}\p{N}])?\.)+(?:ee|fi|lv|ru|com|org|net|eu|edu|gov|io|uk|de|fr|se|no)(?![\p{L}\p{N}-])(?:\/[^\s<>"\u0000-\u001f]*)?/giu)) {
      const value=trimURL(match[0]);
      if(/\.NET$/u.test(value)&&/^[ \t]+(?:arendaj|developer|framework|runtime)/iu.test(urlShadow.text.slice(match.index+value.length)))continue;
      try{if(new URL('https://'+value).hostname)addURL(match.index,value);}catch{}
    }
    const ipContext=(value,start)=>{
      const before=text.slice(Math.max(0,start-42),start);
      if(/\b(?:version|versioon|versio|versija|версия|punkt|section)\s*[:=]?[ \t]*$/iu.test(before))return false;
      return (value!=='::'||/\[$|\bIPv6\s*[:=]?\s*$/i.test(before))&&ipAddress(value);
    };
    scan(/(?<![\p{L}\p{N}_.])(?:\d{1,3}\.){3}\d{1,3}(?![\p{L}\p{N}_]|\.\d)/gu,'IP_ADDRESS',ipContext);
    scan(/(?<![\p{L}\p{N}_.:])(?:[\da-f]{0,4}:){2,7}(?:(?:\d{1,3}\.){3}\d{1,3}|[\da-f]{0,4})(?![\p{L}\p{N}_:]|\.\d)/giu,'IP_ADDRESS',ipContext);
    scan(/(?<!\d)[1-8]\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{4}(?!\d)/g,'EE_PERSONAL_CODE',value=>{
      const checks=personalCodeChecks(value);return checks.checksum&&checks.calendar?'checksum-and-calendar':'possible-identifier';
    });
    scan(ibanPattern,'IBAN_CODE',value=>validIban(value)?'checksum':'possible-identifier');
    scan(/(?<![\p{L}\p{N}])\d{6}[+\-YXWVUABCDEF]\d{3}[0-9A-Z](?![\p{L}\p{N}])/giu,'FI_PERSONAL_CODE',value=>finnishPersonalCodeInfo(value)?'checksum-and-calendar':'possible-identifier');
    const ibans=raw.filter(span=>span.kind==='IBAN_CODE');
    let ibanIndex=0;
    for(const card of cardMatches(text)){
      while(ibans[ibanIndex]?.end<=card.start)ibanIndex++;
      if(!(ibans[ibanIndex]?.start<card.end))raw.push(card);
    }
    raw.push(...phoneCandidates(text,phoneCountry));
    raw.push(...organizationCodeCandidates(text,organizationCodes));
    scan(/\b\d{2,3}[ -]?[A-Z]{3}\b/g,'CAR_NUMBER',(value,start)=>!/(?:EUR|USD|EEK|GBP|PDF)$/.test(value)&&context('car',start,value.length)?'contextual-candidate':false);
    scan(/\b[A-Z]{2}\d{7}\b/g,'EST_ID_DOC',(value,start)=>context('document',start,value.length)?'contextual-candidate':false);
    scan(/\b0x[\da-f]{40}\b/gi,'CRYPTO',()=> 'address-shape-only');
    scan(/\b(?:[13][a-km-zA-HJ-NP-Z1-9]{25,34}|bc1[ac-hj-np-z02-9]{25,62})\b/g,'CRYPTO',()=> 'address-shape-only');
    scan(/(?<![\p{L}\p{N}_.])-?\d{1,2}\.\d{3,8}\s*[,;]\s*-?\d{1,3}\.\d{3,8}(?![\p{L}\p{N}_]|\.\d)/gu,'GEO_COORDINATE',value=>{
      const [lat,lon]=value.split(/[,;]/).map(Number);return Math.abs(lat)<=90&&Math.abs(lon)<=180?'coordinate-range':false;
    });
    for(const book of books){
      for(let i=raw.length-1;i>=0;i--)if(!raw[i].codepoint_offsets&&raw[i].start<book.end&&book.start<raw[i].end)raw.splice(i,1);
      raw.push(book);
    }
    const dms=/(\d{1,3})°[ \t]*(?:(\d{1,2})[′'][ \t]*)?(?:(\d{1,2}(?:\.\d+)?)[″"][ \t]*)?([NSEW])/gi;
    scan(/\b\d{1,2}°[ \t]*(?:\d{1,2}[′'][ \t]*)?(?:\d{1,2}(?:\.\d+)?[″"][ \t]*)?[NS][ \t]*[,;]?[ \t]*\d{1,3}°[ \t]*(?:\d{1,2}[′'][ \t]*)?(?:\d{1,2}(?:\.\d+)?[″"][ \t]*)?[EW]\b/gi,'GEO_COORDINATE',value=>{
      const parts=[...value.matchAll(dms)];
      return parts.length===2&&parts.every((part,i)=>{
        const degrees=Number(part[1]),minutes=Number(part[2]||0),seconds=Number(part[3]||0);
        return minutes<60&&seconds<60&&degrees+minutes/60+seconds/3600<=(i===0?90:180);
      })?'coordinate-range':false;
    });
    for(const term of denylist.slice(0,100)) {
      if(typeof term!=='string'||!term.trim()||term.length>200)continue;
      const escaped=matchingText(term.trim()).replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
      scan(new RegExp(`(?<![\\p{L}\\p{N}])${escaped}(?![\\p{L}\\p{N}])`,'giu'),'DENYLIST_MATCH',()=> 'user-term');
    }
    // A single linear offset table, not Array.from(prefix) per match (quadratic
    // on long documents). Never attach the sensitive surface string to results.
    const offsets=new Uint32Array(text.length+1);let units=0,points=0;
    for(const char of text){offsets[units]=points;units+=char.length;points++;}
    offsets[units]=points;
    return raw.map(({codepoint_offsets,...span})=>codepoint_offsets?span:({...span,start:offsets[span.start],end:offsets[span.end]}))
      .sort((a,b)=>a.start-b.start||b.end-a.end||a.kind.localeCompare(b.kind));
  }

  function detectDateBearingNumbers(text,dates=[]) {
    const fragments=new Map();
    for(const item of dates)for(const value of [item.normalized,item.range_end,...(item.alternatives||[])]) {
      const m=String(value||'').match(/^(\d{4})-(\d{2})-(\d{2})$/);if(!m)continue;
      const [,year,month,day]=m;
      for(const [encoding,part] of [['YYYYMMDD',year+month+day],['YYMMDD',year.slice(2)+month+day],['DDMMYYYY',day+month+year],['DDMMYY',day+month+year.slice(2)]]) {
        if(!fragments.has(part))fragments.set(part,{matched_date:value,encoding});
      }
    }
    const output=[],chars=Array.from(text),offsets=new Uint32Array(text.length+1);let units=0,points=0;
    for(const char of chars){offsets[units]=points;units+=char.length;points++;}offsets[units]=points;
    for(const match of text.matchAll(/(?<!\d)\d{8,40}(?!\d)/g)) {
      let evidence=null;
      for(const size of [8,6]) {
        if(size===6&&match[0].length<9)continue;
        for(let i=0;i<=match[0].length-size;i++)if(fragments.has(match[0].slice(i,i+size))){evidence=fragments.get(match[0].slice(i,i+size));break;}
        if(evidence)break;
      }
      if(evidence)output.push({start:offsets[match.index],end:offsets[match.index+match[0].length],kind:'DATE_BEARING_NUMBER',
        source:'recognised-date-fragment',validation:'possible-date-encoding',...evidence});
    }
    return output;
  }

  function maskSensitiveText(text,spans=detectSensitiveSpans(matchingText(text))) {
    const chars=Array.from(text),mask=new Uint8Array(chars.length);
    for(const {start,end} of spans)mask.fill(1,start,end);
    return chars.map((char,i)=>mask[i]&&/[\p{L}\p{N}]/u.test(char)?'x':char).join('');
  }

  function recognizeStructured(text,{dates=[],entities=[],...context}={}) {
    const dated=dates.filter(d=>Number.isSafeInteger(d.start)&&Number.isSafeInteger(d.end)&&d.start<d.end)
      .sort((a,b)=>a.start-b.start);
    // Both streams are sorted by codepoint offset. Use the furthest date end
    // at this position to suppress phone candidates fully contained in a date.
    let cursor=0,dateEnd=0;
    const money=detectMoneySpans(text,{entities,language:context.language});
    let moneyIndex=0,ipEnd=0;
    const sensitive=detectSensitiveSpans(text,context).filter(span=>{
      if(span.kind==='IP_ADDRESS'){
        if(span.end<=ipEnd)return false;
        ipEnd=span.end;
      }
      if(span.kind==='GEO_COORDINATE'){
        while(money[moneyIndex]?.end<=span.start)moneyIndex++;
        if(money[moneyIndex]?.start<span.end)return false;
      }
      if(span.kind!=='PHONE_NUMBER')return true;
      while(dated[cursor]?.start<=span.start)dateEnd=Math.max(dateEnd,dated[cursor++].end);
      return span.end>dateEnd;
    });
    return {
      sensitive:[...sensitive,...detectDateBearingNumbers(text,dates)],
      money,
    };
  }

  const withSpacing=fn=>(text,...args)=>fn(matchingText(text),...args);
  return Object.freeze({recognizeStructured:withSpacing(recognizeStructured),
    detectMoneySpans:withSpacing(detectMoneySpans),detectSensitiveSpans:withSpacing(detectSensitiveSpans),
    detectDateBearingNumbers,
    maskSensitiveText,luhn,validIban,personalCodeChecks,normalisePhone,countryForLanguage,
    finnishPersonalCodeInfo,validFinnishBusinessCode});
}
