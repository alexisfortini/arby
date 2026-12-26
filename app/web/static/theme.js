// A phone can accept a tap before the deferred controls finish downloading.
// Preserve that single explicit action until the chat is interactive.
(() => {
    let intent;
    function beforeReady(event) {
        const action=event.target.closest('[data-prompt],#sendChat');
        if(!action || !action.closest('#chatWorkspace') || document.getElementById('chatWorkspace')?.dataset.ready) return;
        event.preventDefault();
        event.stopImmediatePropagation();
        intent=action;
    }
    document.addEventListener('click',beforeReady,true);
    document.addEventListener('rb-chat-ready',()=>{
        document.removeEventListener('click',beforeReady,true);
        intent?.click();
        intent=null;
    },{once:true});
})();

/* Apply the saved appearance before the page paints. */
(() => {
    const root = document.documentElement;
    const offset = new Date().getTimezoneOffset();
    if (!document.cookie.split('; ').includes('rb-offset=' + offset)) {
        document.cookie = 'rb-offset=' + offset + '; path=/; max-age=31536000; SameSite=Lax' + (location.protocol === 'https:' ? '; Secure' : '');
    }
    const system = window.matchMedia('(prefers-color-scheme: dark)');
    let preference = null;
    try { preference = localStorage.getItem('arby-theme'); } catch (_) { /* Storage can be unavailable. */ }
    if (!['light', 'dark'].includes(preference)) preference = null;

    function apply(theme) {
        root.dataset.theme = theme;
        // Only explicit overrides belong to the native window. Sending a
        // resolved color for Auto would lock WebKit to the previous system mode.
        if (window === top && navigator.userAgent.includes('RBPalette/1')) {
            window.webkit?.messageHandlers?.rbPhone?.postMessage({
                action:'palette', preference:preference || 'auto', theme
            });
        }
        document.querySelectorAll('[data-appearance]').forEach(select => select.value = preference || 'auto');
        root.style.colorScheme = theme;
        document.querySelectorAll('[data-theme-toggle]').forEach(button => {
            button.setAttribute('aria-pressed', String(theme === 'dark'));
            button.title = `Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`;
        });
        const meta = document.querySelector('meta[name="theme-color"]');
        if (meta) meta.content = theme === 'dark' ? '#0c0c0c' : '#fafafa';
    }

    apply(preference || (system.matches ? 'dark' : 'light'));
    document.addEventListener('DOMContentLoaded', () => apply(root.dataset.theme));
    document.addEventListener('change', event => {
        if (!event.target.matches('[data-appearance]')) return;
        preference = event.target.value === 'auto' ? null : event.target.value;
        try {
            if (preference) localStorage.setItem('arby-theme', preference);
            else localStorage.removeItem('arby-theme');
        } catch (_) { /* The current page can still switch. */ }
        apply(preference || (system.matches ? 'dark' : 'light'));
    });
    document.addEventListener('click', event => {
        if (!event.target.closest('[data-theme-toggle]')) return;
        preference = root.dataset.theme === 'dark' ? 'light' : 'dark';
        try { localStorage.setItem('arby-theme', preference); } catch (_) { /* Keep the in-memory choice. */ }
        apply(preference);
    });
    system.addEventListener('change', event => {
        if (!preference) apply(event.matches ? 'dark' : 'light');
    });
    window.addEventListener('storage', event => {
        if (event.key !== 'arby-theme') return;
        preference = ['light', 'dark'].includes(event.newValue) ? event.newValue : null;
        apply(preference || (system.matches ? 'dark' : 'light'));
    });
})();

// A local visual preference only. The system accessibility setting takes priority.
(() => {
    const root = document.documentElement;
    const motion = matchMedia('(prefers-reduced-motion: reduce)');
    let enabled = true;
    try { enabled = localStorage.getItem('arby-glow') !== 'off'; } catch {}
    function sync() {
        root.toggleAttribute('data-still', motion.matches || !enabled);
        const button = document.querySelector('[data-glow-toggle]');
        if (button) {
            button.hidden = motion.matches;
            button.setAttribute('aria-pressed', String(enabled && !motion.matches));
        }
    }
    sync();
    motion.addEventListener('change', sync);
    document.addEventListener('DOMContentLoaded', sync);
    document.addEventListener('click', event => {
        if (!event.target.closest('[data-glow-toggle]')) return;
        enabled = !enabled;
        try { localStorage.setItem('arby-glow', enabled ? 'on' : 'off'); } catch {}
        sync();
    });
})();
