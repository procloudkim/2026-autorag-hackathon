import assert from 'node:assert/strict';
import { parseAnalysis } from './lib/request.mjs';
const good = {company:'신라젠',cutoff:'2019-07-10',question:'  조건은?  '};
assert.equal(parseAnalysis(good).question,'조건은?');
for(const patch of [{company:'다른 기업'},{cutoff:'2019-02-31'},{question:' '},{url:'http://localhost'}]){
  assert.throws(()=>parseAnalysis({...good,...patch}));
}
assert.equal(parseAnalysis({...good, company:'대양금속'}).company,'대양금속');
assert.throws(()=>parseAnalysis({...good,cutoff:'0000-02-01'}));
