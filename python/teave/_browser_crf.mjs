// Rapido's exported weights already include the learned BIO constraints.
function checkCRF(crf, width) {
  const vector=values=>Array.isArray(values)&&values.length===width&&values.every(Number.isFinite);
  if (!width || !vector(crf?.start) || !vector(crf.end) ||
      !Array.isArray(crf.transitions) || crf.transitions.length!==width ||
      !crf.transitions.every(vector)) {
    throw new Error('Invalid trained Rapido CRF parameters');
  }
}

// Viterbi sequence decoding, with first-index ties matching the native model.
// Browser windows are unpadded; all their logits participate in the path.
export function decodeCRF(rows, crf) {
  if (!rows.length) return [];
  const width=crf.start.length;
  let delta=crf.start.map((score,j)=>score+rows[0][j]);
  const history=[];
  for (const row of rows.slice(1)) {
    const previous=new Int32Array(width), next=new Array(width);
    for (let j=0;j<width;j++) {
      let best=-Infinity, tag=0;
      for (let i=0;i<width;i++) {
        const score=delta[i]+crf.transitions[i][j];
        if (score>best) {best=score;tag=i;}
      }
      previous[j]=tag;next[j]=best+row[j];
    }
    history.push(previous);delta=next;
  }
  let last=0;
  for (let j=1;j<width;j++) if(delta[j]+crf.end[j]>delta[last]+crf.end[last])last=j;
  const path=[last];
  for (let i=history.length-1;i>=0;i--) {last=history[i][last];path.push(last);}
  return path.reverse();
}
