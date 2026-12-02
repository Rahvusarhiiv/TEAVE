import {test} from 'node:test';
import assert from 'node:assert/strict';
import {decodeCRF} from '../python/teave/_browser_crf.mjs';

test('Rapido uses a sequence path rather than independent token argmax',()=>{
  const crf={start:[0,-10000],end:[0,0],transitions:[[0,-10000],[0,1]]};
  assert.deepEqual(decodeCRF([[0,100],[0,100]],crf),[0,0]);
  assert.deepEqual(decodeCRF([[0,0]],{...crf,start:[0,0]}),[0]);
  assert.deepEqual(decodeCRF([],crf),[]);
});
