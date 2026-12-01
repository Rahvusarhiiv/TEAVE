// This module is delivered by the TEAVE wheel. The host supplies the browser
// Transformers.js runtime, not predictions or a language/model table.
export function createBrowserEngine(runtime, {modelBase, files = [], wasmPaths, emit = ()=>{}} = {}) {
  const {env, AutoTokenizer, AutoModelForTokenClassification} = runtime;
  const localFiles = new Map();
  for (const file of files) {
    const parts = file.webkitRelativePath.split('/');
    const index = parts.findIndex(part=>['xlm-roberta-ner','finbert-ner','rubert-multiconer'].includes(part));
    if(index>=0) localFiles.set(parts.slice(index).join('/'),file);
  }
  const base = !files.length && modelBase ? new URL(modelBase) : null;
  if (base && (base.username || base.password || base.search || base.hash ||
      (base.protocol!=='https:' && !(base.protocol==='http:' && ['localhost','127.0.0.1'].includes(base.hostname))))) {
    throw new Error('TEAVE needs a credential-free HTTPS model host.');
  }
  if (base && !base.pathname.endsWith('/')) base.pathname += '/';
  const prefix='/__teave_models__/';
  env.allowLocalModels=true;
  env.allowRemoteModels=false;
  env.localModelPath=prefix;
  // Avoid reusing a cache entry from another host or another selected folder.
  env.useBrowserCache=false;
  env.fetch=async (input, options) => {
    const url=new URL(input instanceof Request ? input.url : input,globalThis.location.href);
    if (url.origin!==globalThis.location.origin || !url.pathname.startsWith(prefix)) {
      throw new Error('Unexpected TEAVE model asset request');
    }
    const relative=url.pathname.slice(prefix.length);
    if (!/^[\w-]+\/(?:[\w.-]+\.json|onnx\/model\.onnx(?:_data(?:_\d+)?)?)$/.test(relative)) {
      throw new Error('Invalid FP32 model asset');
    }
    if (files.length) {
      const file=localFiles.get(relative);
      return file ? new Response(file,{headers:{'Content-Length':String(file.size)}})
                  : new Response(null,{status:404});
    }
    if (!base) throw new Error('Choose a TEAVE FP32 model folder in Settings.');
    return fetch(new URL(relative,base),{method:'GET',credentials:'omit',referrerPolicy:'no-referrer',signal:options?.signal});
  };
  const wasm=env.backends.onnx.wasm;
  wasm.wasmPaths=wasmPaths;
  wasm.proxy=false;
  wasm.initTimeout=30000;
  let model, tokenizer, key, threadCount;
  const dispose=async()=>{
    const previous=model;
    model=tokenizer=key=null;
    if(previous)await previous.dispose();
  };

  async function infer(text, spec, {device, threads}) {
    if (!['wasm','webgpu'].includes(device) || !Number.isInteger(threads) || threads<1 || threads>32) {
      throw new Error('Invalid TEAVE execution settings');
    }
    if (!base && !localFiles.size) throw new Error('Choose a TEAVE FP32 model folder in Settings.');
    const wanted=`${spec.id}:${device}`;
    if (key!==wanted) await dispose();
    const started=performance.now();
    if (!model) {
      emit(`Loading ${spec.source} · FP32`,.16);
      let response;
      try { response=await env.fetch(`${prefix}${spec.id}/provenance.json`,{signal:AbortSignal.timeout(15000)}); }
      catch { throw new Error('TEAVE could not read the FP32 model host. Check its CORS policy or select a local folder.'); }
      if (!response.ok) throw new Error(`The selected FP32 model source does not contain ${spec.id}.`);
      const provenance=await response.json();
      if (provenance.dtype!=='fp32'||provenance.source_model!==spec.source||provenance.source_revision!==spec.revision) {
        throw new Error(`Expected the TEAVE FP32 export of ${spec.source} at ${spec.revision}.`);
      }
      // ORT sets the thread count on first initialization; a host must create
      // a fresh engine/worker when this setting changes.
      threadCount??=globalThis.crossOriginIsolated ? threads : 1;
      wasm.numThreads=threadCount;
      tokenizer=await AutoTokenizer.from_pretrained(spec.id);
      model=await AutoModelForTokenClassification.from_pretrained(spec.id,{
        device,dtype:'fp32',progress_callback:info=>{
          if(info.status==='progress')emit(`Loading ${spec.source} · FP32 · ${Math.round(info.progress||0)}%`,.16+(info.progress||0)*.0024);
        },
      });
      key=wanted;
    }
    const inferStarted=performance.now();
    let start=0, chunks=0;
    const unique=new Map();
    while(start<text.length) {
      let end=Math.min(start+650,text.length);
      if(end<text.length) {
        const boundary=text.lastIndexOf(' ',end);
        if(boundary>start+300)end=boundary;
      }
      let chunk,pieces;
      do {
        if (/[\uD800-\uDBFF]/u.test(text[end-1]))end--;
        chunk=text.slice(start,end);
        pieces=tokenizer.tokenize(chunk,{add_special_tokens:true});
        if(pieces.length<=512)break;
        end=start+Math.floor((end-start)*.75);
      } while(end>start);
      if(end<=start)throw new Error('The TEAVE tokenizer could not advance');
      const offsets=spec.tokenizer==='wordpiece' ? wordpieceOffsets(chunk,pieces,tokenizer.config) : sentencepieceOffsets(chunk,pieces);
      emit(`Recognising names · ${Math.round(end/text.length*100)}%`,.42+.4*end/text.length);
      const input=tokenizer(chunk);
      let output;
      try {
        output=await model(input);
        const {data,dims}=output.logits, width=dims.at(-1), labels=model.config.id2label;
        if(dims.length!==3||dims[0]!==1||dims[1]!==pieces.length)throw new Error('Tokenizer and model output lengths differ');
        const predictions=pieces.map((_,index)=>{
          const row=data.subarray(index*width,(index+1)*width);
          let winner=0;
          for(let i=1;i<width;i++)if(row[i]>row[winner])winner=i;
          const score=1/row.reduce((sum,value)=>sum+Math.exp(value-row[winner]),0);
          return {entity:labels[winner],index,score};
        });
        for(const span of entitySpans(chunk,predictions,offsets,start)){
          const identity=`${span.start}:${span.end}:${span.label}`;
          if(!unique.has(identity)||unique.get(identity).score<span.score)unique.set(identity,span);
        }
      } finally {
        for(const tensor of Object.values(input))tensor?.dispose?.();
        for(const tensor of Object.values(output||{}))tensor?.dispose?.();
      }
      chunks++;
      if(end>=text.length)break;
      start=Math.max(start+1,end-90);
      while(start<end && /[\p{L}\p{M}\p{N}]/u.test(text[start-1]) && /[\p{L}\p{M}\p{N}]/u.test(text[start]))start++;
    }
    return {entities:codepointSpans(text,[...unique.values()]),load_ms:Math.round(inferStarted-started),
      inference_ms:Math.round(performance.now()-inferStarted),chunks,device,dtype:'fp32',
      threads:threadCount,cross_origin_isolated:Boolean(globalThis.crossOriginIsolated)};
  }

  return {infer,dispose};
}
