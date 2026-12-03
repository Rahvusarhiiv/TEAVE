import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';

// Use the very same combined ES module delivered by the wheel (its span
// helpers are declarations, not separate browser network imports).
const names=['_browser_spans.mjs','_browser_crf.mjs','_browser_engine.mjs'];
const source=(await Promise.all(names.map(name=>readFile(new URL('../python/teave/'+name,import.meta.url),'utf8')))).join('\n');
const {createBrowserEngine}=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));

test('one tokenizer pass per window; exact matches reuse local spans, not model runs',async()=>{
  const fetcher=globalThis.fetch,location=globalThis.location;
  globalThis.location=new URL('https://app.example/');
  globalThis.fetch=async()=>Response.json({dtype:'fp32',source_model:'test',source_revision:'version1'});
  let encoded=0,runs=0;
  class Tensor{
    constructor(dtype,data,dims){Object.assign(this,{dtype,data,dims});}
    dispose(){}
  }
  const tokenizer={
    config:{},return_token_type_ids:true,
    _tokenizer:{encode(text,options){
      assert.equal(options.return_token_type_ids,true);
      encoded++;
      const tokens=['[CLS]',...text.split(' '),'[SEP]'],ids=tokens.map((_,i)=>10+i);
      return {tokens,ids,attention_mask:ids.map(()=>1),token_type_ids:ids.map(()=>0)};
    }},
    tokenize(){assert.fail('the compatibility tokenizer should not run twice');}
  };
  const model=async input=>{
    runs++;
    const [batch,size]=input.input_ids.dims;
    assert.equal(batch,1);
    assert.deepEqual([...input.token_type_ids.data],Array(size).fill(0n));
    const data=new Float32Array(size*3);
    for(let i=0;i<size;i++)data[i*3+(i===1?1:i===2?2:0)]=10;
    return {logits:{data,dims:[1,size,3]}};
  };
  Object.assign(model,{config:{id2label:{0:'O',1:'B-PER',2:'I-PER'}},dispose:async()=>{}});
  const engine=createBrowserEngine({Tensor,env:{backends:{onnx:{wasm:{}}}},
    AutoTokenizer:{from_pretrained:async()=>tokenizer},
    AutoModelForTokenClassification:{from_pretrained:async()=>model}});
  const spec={id:'mock',source:'test',revision:'version1',asset_url:'https://assets.example/',tokenizer:'wordpiece',decoder:'argmax'};
  const options={device:'wasm',threads:1};
  try{
    const first=await engine.infer('Ada Example',spec,options);
    const repeated=await engine.infer('Ada Example',spec,options);
    assert.equal(first.entities.length,1);
    assert.deepEqual(repeated.entities,first.entities);
    assert.equal(repeated.model_runs,0);
    assert.equal(repeated.reused_chunks,1);
    assert.equal(encoded,1);
    assert.equal(runs,1);
    const edited=await engine.infer('Ada Examples',spec,options);
    assert.equal(edited.entities[0].end,'Ada Examples'.length);
    assert.equal(edited.model_runs,1);
    assert.equal((await engine.infer('Ada Examples',spec,{...options,reuseWindows:false})).model_runs,1);
    await engine.dispose();
    assert.equal((await engine.infer('Ada Examples',spec,options)).model_runs,1);
  }finally{globalThis.fetch=fetcher;globalThis.location=location;}
});
