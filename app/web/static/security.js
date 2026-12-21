/* Same-origin CSRF protection for existing forms and fetch-based actions. */
(() => {
    window.localDateISO = (value = new Date()) => `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(2, '0')}-${String(value.getDate()).padStart(2, '0')}`;
    const token = () => document.querySelector('meta[name="csrf-token"]')?.content;
    function protect(form) {
        if (!token() || !form || (form.getAttribute('method') || 'get').toLowerCase() === 'get') return;
        if (new URL(form.getAttribute('action') || location.href, location.href).origin !== location.origin) return;
        let field = form.querySelector('input[name="csrf_token"]');
        if (!field) {
            field = document.createElement('input');
            field.type = 'hidden'; field.name = 'csrf_token'; form.append(field);
        }
        field.value = token();
        if (document.body.dataset.kitchen) {
            let origin = form.querySelector('input[name="_rb_kitchen"]');
            if (!origin) {
                origin = document.createElement('input');
                origin.type = 'hidden'; origin.name = '_rb_kitchen'; form.append(origin);
            }
            origin.value = document.body.dataset.kitchen;
        }
    }
    document.addEventListener('submit', event => protect(event.target), true);
    const nativeSubmit = HTMLFormElement.prototype.submit;
    HTMLFormElement.prototype.submit = function() { protect(this); return nativeSubmit.call(this); };
    const nativeFetch = window.fetch.bind(window);
    window.fetch = (input, init = {}) => {
        const url = new URL(input instanceof Request ? input.url : input, location.href);
        const method = (init.method || (input instanceof Request ? input.method : 'GET')).toUpperCase();
        if (url.origin === location.origin && !['GET', 'HEAD', 'OPTIONS'].includes(method)) {
            const headers = new Headers(init.headers || (input instanceof Request ? input.headers : undefined));
            headers.set('X-CSRF-Token', token() || '');
            if (document.body.dataset.kitchen) headers.set('X-RB-Kitchen', document.body.dataset.kitchen);
            init = {...init, headers};
        }
        return nativeFetch(input, init);
    };
    document.addEventListener('DOMContentLoaded', () => document.querySelectorAll('form').forEach(protect));
})();
