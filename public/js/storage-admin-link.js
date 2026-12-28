'use strict';
(async () => {
    const button = document.getElementById('storage-admin-button');
    try {
        const response = await fetch('/storage-admin/available', { cache: 'no-store', redirect: 'manual' });
        if (response.status !== 204) return;
        button.hidden = false;
        button.style.removeProperty('display');
        button.addEventListener('click', () => { location.href = '/storage-admin/'; });
    } catch { /* Optional host integration is not installed. */ }
})();
