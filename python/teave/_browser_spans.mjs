// WordPiece alignment for the pinned cased BERT export. Fail closed on a
// mismatch; repeated names must follow the tokenizer's forward position.
export function wordpieceOffsets(text, pieces, config = {}) {
  let normalized = '';
  const starts = [], ends = [];
  let original = 0;
  for (const char of text) {
    const begin = original;
    original += char.length;
    if (/[\u0000\ufffd\p{Cc}\p{Cf}]/u.test(char) && !/\s/u.test(char)) continue;
    let value = /\s/u.test(char) ? ' ' : char;
    if (config.do_lower_case) value = value.toLowerCase();
    if (config.strip_accents === true || (config.strip_accents == null && config.do_lower_case)) {
      value = value.normalize('NFD').replace(/\p{M}/gu, '');
    }
    for (let i = 0; i < value.length; i++) {
      normalized += value[i]; starts.push(begin); ends.push(original);
    }
  }
  let cursor = 0;
  const special = new Set([config.cls_token || '[CLS]', config.sep_token || '[SEP]', config.pad_token || '[PAD]']);
  return pieces.map(piece => {
    if (special.has(piece)) return null;
    const continuation = piece.startsWith('##');
    if (!continuation) while (normalized[cursor] === ' ') cursor++;
    if (piece === (config.unk_token || '[UNK]')) {
      // Unknown pieces are never highlighted. Consume their basic-token span
      // so that following tokens still align, including unsupported glyphs.
      const tail = normalized.slice(cursor);
      const token = tail.match(/^[\p{L}\p{M}\p{N}_]+|^./u)?.[0];
      if (!token) throw new Error('Cannot align unknown token');
      cursor += token.length;
      return null;
    }
    const value = continuation ? piece.slice(2) : piece;
    if (!normalized.startsWith(value, cursor)) {
      throw new Error(`Source alignment failed at character ${cursor}; no highlights were guessed.`);
    }
    const span = {start: starts[cursor], end: ends[cursor+value.length-1]};
    cursor += value.length;
    return span;
  });
}

// SentencePiece uses NFKC and a leading metaspace marker, unlike WordPiece's ##.
// Map normalised graphemes back to untouched UTF-16 source positions. Alignment
// is forward-only: never search ahead for a later copy of a repeated name.
export function sentencepieceOffsets(text, pieces) {
  let normalized = '';
  const starts = [], ends = [];
  const segments = new Intl.Segmenter(undefined, {granularity:'grapheme'}).segment(text);
  for (const {segment, index} of segments) {
    const value = segment.normalize('NFKC').replace(/[\u0001-\u0008\u000B\u000E-\u001F\u007F\u008F\u009F]/gu, '')
      .replace(/[\s\u200B-\u200F\u2581\uFEFF\uFFFD]/gu, ' ');
    for (const char of value) for (let i=0; i<char.length; i++) {
      normalized += char[i]; starts.push(index); ends.push(index+segment.length);
    }
  }
  let cursor = 0;
  const special = new Set(['<s>', '</s>', '<pad>']);
  return pieces.map(piece=>{
    if (special.has(piece)) return null;
    if (piece.startsWith('▁')) while (normalized[cursor] === ' ') cursor++;
    if (piece === '<unk>') {
      const char = Array.from(normalized.slice(cursor))[0];
      if (!char) throw new Error('Cannot align unknown SentencePiece token');
      cursor += char.length;
      return null;
    }
    const value = piece.replaceAll('▁', ' ').trimStart();
    if (!value) return null;
    if (!normalized.startsWith(value, cursor)) throw new Error(`Source alignment failed at character ${cursor}; no highlights were guessed.`);
    const span = {start:starts[cursor], end:ends[cursor+value.length-1]};
    cursor += value.length;
    return span;
  });
}

export function entitySpans(text, predictions, offsets, base = 0) {
  const aliases = {PER: 'PERSON', PERSON: 'PERSON', ORG: 'ORGANIZATION', ORGANIZATION: 'ORGANIZATION', CORP: 'ORGANIZATION', GRP: 'ORGANIZATION', LOCATION: 'LOCATION', LOC: 'LOCATION', GPE: 'LOCATION'};
  const result = [];
  let active = null;
  const close = () => {
    if (active) {
      result.push({...active, score: active.total/active.count});
      delete result.at(-1).total; delete result.at(-1).count;
    }
    active = null;
  };
  for (const prediction of predictions) {
    const [prefix, raw] = prediction.entity.split('-');
    const label = aliases[raw];
    const span = offsets[prediction.index];
    if (!label || !span) { close(); continue; }
    if (prefix !== 'I' || active?.label !== label ||
        /\S/u.test(text.slice(active.end-base, span.start))) {
      close();
      active = {label, raw_label: prediction.entity, start: base+span.start, end: base+span.end, total: 0, count: 0};
    }
    active.end = base+span.end;
    active.total += prediction.score; active.count++;
  }
  close();
  return result;
}

export function codepointSpans(text, spans) {
  const targets = [...new Set(spans.flatMap(span=>[span.start,span.end]))].sort((a,b)=>a-b);
  const positions=new Map();
  let offset=0, codepoint=0;
  for (const target of targets) {
    while (offset<target) {offset+=text.codePointAt(offset)>0xffff?2:1;codepoint++;}
    if(offset!==target)throw new Error('Entity boundary splits a Unicode character');
    positions.set(target,codepoint);
  }
  return spans.map(span=>({...span,start:positions.get(span.start),end:positions.get(span.end)}));
}
