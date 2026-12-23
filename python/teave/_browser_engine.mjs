// This module is delivered by the TEAVE wheel. The host supplies the browser
// Transformers.js runtime, not predictions or a language/model table.
export function createBrowserEngine(runtime, {modelBase, wasmPaths, emit = ()=>{}} = {}) {
  const {env, AutoTokenizer, AutoModelForTokenClassification, PreTrainedModel} = runtime;
  const loopback = ['localhost','127.0.0.1'];
  function checkedBase(value) {
    const base = new URL(value);
    const localPreview = base.protocol==='http:' && loopback.includes(base.hostname)
      && loopback.includes(globalThis.location?.hostname);
    if (base.username || base.password || base.search || base.hash ||
        (base.protocol!=='https:' && !localPreview)) {
      throw new Error('TEAVE needs a credential-free HTTPS model host.');
    }
    if (!base.pathname.endsWith('/')) base.pathname += '/';
    return base;
  }
  const override=modelBase ? checkedBase(modelBase) : null;
  let activeBase, activeId, nestedMetadata;
  const prefix='/__teave_models__/';
  env.allowLocalModels=true;
  env.allowRemoteModels=false;
  env.localModelPath=prefix;
  // Avoid reusing a Transformers.js entry from a different host. Ordinary
  // browser HTTP caching still uses the real, versioned asset URLs.
  env.useBrowserCache=false;
  env.fetch=async (input, options) => {
    const url=new URL(input instanceof Request ? input.url : input,globalThis.location.href);
    if (url.origin!==globalThis.location.origin || !url.pathname.startsWith(prefix)) {
      throw new Error('Unexpected TEAVE model asset request');
    }
    const match=/^([\w-]+)\/([\w.-]+\.json|onnx\/(?:provenance\.json|model\.onnx(?:_data(?:_\d+)?)?))$/.exec(url.pathname.slice(prefix.length));
    if (!match || match[1]!==activeId || !activeBase) {
      throw new Error('Invalid FP32 model asset');
    }
    const path=nestedMetadata && ['config.json','crf.json'].includes(match[2]) ? 'onnx/'+match[2] : match[2];
    return fetch(new URL(path,activeBase),{method:'GET',credentials:'omit',referrerPolicy:'no-referrer',signal:options?.signal});
  };
  const wasm=env.backends.onnx.wasm;
  wasm.wasmPaths=wasmPaths;
  wasm.proxy=false;
  wasm.initTimeout=30000;
  let model, tokenizer, key, crf, threadCount, previousChunks=new Map();
  const dispose=async()=>{
    const previous=model;
    model=tokenizer=key=crf=null;
    previousChunks.clear();
    if(previous)await previous.dispose();
  };

  async function infer(text, spec, {device, threads, reuseWindows=true}) {
    if (!['wasm','webgpu'].includes(device) || !Number.isInteger(threads) || threads<1 || threads>32) {
      throw new Error('Invalid TEAVE execution settings');
    }
    const wanted=JSON.stringify([spec.id,spec.source,spec.revision,spec.asset_url,spec.decoder,device]);
    if (key!==wanted) await dispose();
    const started=performance.now();
    if (!model) {
      activeId=spec.id;
      nestedMetadata=!override && spec.decoder==='crf' && spec.provenance_file==='onnx/provenance.json';
      activeBase=override ? new URL(`${spec.id}/`,override) : checkedBase(spec.asset_url);
      emit(`Loading ${spec.source} · FP32`,.16);
      let response;
      const provenanceFile=override ? 'provenance.json' : spec.provenance_file ?? 'provenance.json';
      try { response=await env.fetch(`${prefix}${spec.id}/${provenanceFile}`,{signal:AbortSignal.timeout(15000)}); }
      catch { throw new Error('TEAVE could not read the FP32 model host. Check the connection and the host’s CORS policy.'); }
      if (response.status===401 || response.status===403) {
        throw new Error(`The FP32 model for ${spec.source} is not publicly accessible (HTTP ${response.status}).`);
      }
      if (!response.ok) throw new Error(`The FP32 model host did not serve ${spec.id} (HTTP ${response.status}).`);
      const provenance=await response.json();
      if (provenance.dtype!=='fp32'||provenance.source_model!==spec.source||provenance.source_revision!==spec.revision ||
          (spec.decoder==='crf'&&provenance.decoder!=='crf')) {
        throw new Error(`Expected the TEAVE FP32 export of ${spec.source} at ${spec.revision}.`);
      }
      // ORT sets the thread count on first initialization; a host must create
      // a fresh engine/worker when this setting changes.
      threadCount??=globalThis.crossOriginIsolated ? threads : 1;
      wasm.numThreads=threadCount;
      tokenizer=await AutoTokenizer.from_pretrained(spec.id);
      const Model=spec.decoder==='crf' ? PreTrainedModel : AutoModelForTokenClassification;
      if (spec.decoder==='crf') {
        const response=await env.fetch(`${prefix}${spec.id}/crf.json`,{signal:AbortSignal.timeout(15000)});
        if (!response.ok) throw new Error(`The trained Rapido CRF could not be loaded (HTTP ${response.status}).`);
        crf=await response.json();
        checkCRF(crf,spec.labels);
      }
      model=await Model.from_pretrained(spec.id,{
        device,dtype:'fp32',progress_callback:info=>{
          if(info.status==='progress')emit(`Loading ${spec.source} · FP32 · ${Math.round(info.progress||0)}%`,.16+(info.progress||0)*.0024);
        },
      });
      key=wanted;
    }
    const inferStarted=performance.now();
    let start=0, chunks=0, unalignedChunks=0, reusedChunks=0, modelRuns=0, lastPercent=-1;
    let tokenizeMs=0, modelMs=0, decodeMs=0;
    const nextChunks=new Map();
    const unique=new Map();
    while(start<text.length) {
      let end=Math.min(start+650,text.length);
      if(end<text.length) {
        const boundary=text.lastIndexOf(' ',end);
        if(boundary>start+300)end=boundary;
      }
      let chunk,pieces,encoded,cached;
      const tokenStarted=performance.now();
      do {
        if (/[\uD800-\uDBFF]/u.test(text[end-1]))end--;
        chunk=text.slice(start,end);
        cached=reuseWindows?(nextChunks.get(chunk)??previousChunks.get(chunk)):undefined;
        if(cached)break;
        // Transformers.js 4.x wraps an encoder that returns tokens and model
        // inputs together. Keep the public two-call path for other runtimes.
        encoded=runtime.Tensor && tokenizer._tokenizer?.encode
          ? tokenizer._tokenizer.encode(chunk,{add_special_tokens:true,return_token_type_ids:tokenizer.return_token_type_ids})
          : null;
        pieces=encoded?.tokens??tokenizer.tokenize(chunk,{add_special_tokens:true});
        if(pieces.length<=512)break;
        end=start+Math.floor((end-start)*.75);
      } while(end>start);
      if(end<=start)throw new Error('The TEAVE tokenizer could not advance');
      tokenizeMs+=performance.now()-tokenStarted;
      const percent=Math.round(end/text.length*100);
      if(percent!==lastPercent) {
        emit(`Recognising names · ${percent}%`,.42+.4*end/text.length);
        lastPercent=percent;
      }
      let output,input,spans;
      try {
        if(cached) {
          spans=cached;
          reusedChunks++;
        } else {
          const alignStarted=performance.now();
          const offsets=spec.tokenizer==='wordpiece' ? wordpieceOffsets(chunk,pieces,tokenizer.config) : sentencepieceOffsets(chunk,pieces);
          if(encoded) {
            input={};
            for(const [name,values] of [['input_ids',encoded.ids],['attention_mask',encoded.attention_mask],['token_type_ids',encoded.token_type_ids]])
              if(values)input[name]=new runtime.Tensor('int64',BigInt64Array.from(values,BigInt),[1,values.length]);
          } else input=tokenizer(chunk);
          tokenizeMs+=performance.now()-alignStarted;
          const modelStarted=performance.now();
          output=await model(input);
          modelMs+=performance.now()-modelStarted;
          modelRuns++;
          const decodeStarted=performance.now();
          const {data,dims}=output.logits, width=dims.at(-1), labels=model.config.id2label;
          if(dims.length!==3||dims[0]!==1||dims[1]!==pieces.length)throw new Error('Tokenizer and model output lengths differ');
          const rows=pieces.map((_,index)=>data.subarray(index*width,(index+1)*width));
          if(crf&&width!==spec.labels)throw new Error('Rapido logits do not match the trained CRF');
          const path=crf ? decodeCRF(rows,crf) : null;
          const predictions=rows.map((row,index)=>{
            let winner=0;
            for(let i=1;i<width;i++)if(row[i]>row[winner])winner=i;
            const label=path?.[index]??winner;
            const score=Math.exp(row[label]-row[winner])/row.reduce((sum,value)=>sum+Math.exp(value-row[winner]),0);
            return {entity:labels[label],index,score};
          });
          spans=entitySpans(chunk,predictions,offsets,0);
          decodeMs+=performance.now()-decodeStarted;
        }
        // The cache belongs to one worker and one model/device. Retain only
        // exact, successful windows from the latest request; offsets are local.
        if(reuseWindows&&nextChunks.size<1024)nextChunks.set(chunk,spans);
        for(const relative of spans){
          const span={...relative,start:relative.start+start,end:relative.end+start};
          const identity=`${span.start}:${span.end}:${span.label}`;
          if(!unique.has(identity)||unique.get(identity).score<span.score)unique.set(identity,span);
        }
      } catch(error) {
        if (!(error instanceof SourceAlignmentError)) throw error;
        unalignedChunks++;
      } finally {
        for(const tensor of Object.values(input||{}))tensor?.dispose?.();
        for(const tensor of Object.values(output||{}))tensor?.dispose?.();
      }
      chunks++;
      if(end>=text.length)break;
      start=Math.max(start+1,end-90);
      while(start<end && /[\p{L}\p{M}\p{N}]/u.test(text[start-1]) && /[\p{L}\p{M}\p{N}]/u.test(text[start]))start++;
    }
    if(reuseWindows)previousChunks=nextChunks;
    return {entities:codepointSpans(text,[...unique.values()]),load_ms:Math.round(inferStarted-started),
      inference_ms:Math.round(performance.now()-inferStarted),chunks,device,dtype:'fp32',
      reused_chunks:reusedChunks,model_runs:modelRuns,tokenization_ms:Math.round(tokenizeMs),
      model_run_ms:Math.round(modelMs),decode_ms:Math.round(decodeMs),
      threads:threadCount,decoder:crf?'crf':'argmax',cross_origin_isolated:Boolean(globalThis.crossOriginIsolated),
      unaligned_chunks:unalignedChunks};
  }

  return {infer,dispose};
}
