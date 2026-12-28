'use strict';
const express = require('express');
const { callBroker, sameOriginAction } = require('./utils/storageAdminRequest');
const path = require('node:path');
const { requireApiAuth, requirePageAuth } = require('./auth');
const authRoutes = require('./routes/authRoutes');
const app = express();
const publicDir = path.join(__dirname, 'public');
app.set('trust proxy', 1);
app.disable('x-powered-by');
app.use(express.json({ limit: '4kb' }));
app.use((req, res, next) => { res.set('Cache-Control', 'no-store'); res.set('X-Content-Type-Options', 'nosniff'); res.set('X-Frame-Options', 'DENY'); next(); });

async function brokerResponse(action, res) {
    try {
        const result = await callBroker(action);
        res.status(result.ok ? 200 : result.busy ? 409 : 503).json(result);
    } catch (error) {
        console.error('HDD broker:', action, error.message);
        res.status(503).json({ ok: false, message: 'HDD管理サービスに接続できません。' });
    }
}
app.use('/api/auth', authRoutes);
app.get('/login.html', (req, res) => res.sendFile(path.join(publicDir, 'login.html')));
app.get('/storage-admin/available', (req, res) => res.sendStatus(204));
app.get('/storage-admin/api/status', requireApiAuth, (req, res) => brokerResponse('status', res));
for (const action of ['eject', 'connect']) {
    app.post('/storage-admin/api/' + action, requireApiAuth, sameOriginAction, (req, res) => brokerResponse(action, res));
}
app.use('/storage-admin', requirePageAuth, (req, res, next) => {
    res.set('Content-Security-Policy', "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'");
    next();
}, express.static(path.join(publicDir, 'storage-admin')));
app.use((req, res) => res.sendStatus(404));
if (require.main === module) app.listen(Number(process.env.PORT || 3001), '0.0.0.0');
module.exports = { app, sameOriginAction, callBroker };
