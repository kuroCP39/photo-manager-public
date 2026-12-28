'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { sameOriginAction, callBroker } = require('../utils/storageAdminRequest');
function check(origin, host, marker, confirm) {
    const headers = { origin, host, 'x-photo-storage-action': marker };
    let next = false, code = 0;
    const res = { status(n) { code=n; return this; }, json(){} };
    sameOriginAction({ get: k=>headers[k], body:{confirm} }, res, ()=>{next=true});
    return { next, code };
}
test('same-origin confirmed action is allowed',()=>assert.deepEqual(check('http://192.168.0.2:8080','192.168.0.2:8080','1',true),{next:true,code:0}));
test('cross-origin action is blocked',()=>assert.equal(check('https://evil.invalid','192.168.0.2:8080','1',true).code,403));
test('missing confirmation/header is blocked',()=>{assert.equal(check('http://pi:8080','pi:8080','1',false).code,403);assert.equal(check('http://pi:8080','pi:8080',undefined,true).code,403)});
test('unknown broker action rejected before socket access',async()=>assert.rejects(callBroker('sh'),/Invalid action/));
