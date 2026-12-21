/* Semantic colors for existing templates and dynamically created Tailwind UI. */
(() => {
    const rgb = name => `rgb(var(--${name}) / <alpha-value>)`;
    const neutralText = {
        100: rgb('ink-faint'), 200: rgb('ink-faint'), 300: rgb('ink-faint'), 400: rgb('ink-muted'),
        500: rgb('ink-muted'), 600: rgb('ink'), 700: rgb('ink'),
        800: rgb('ink-strong'), 900: rgb('ink-strong'), 950: rgb('ink-strong')
    };
    const neutralSurface = {
        50: rgb('surface-soft'), 100: rgb('surface-soft'),
        200: rgb('surface-recessed'), 300: rgb('surface-recessed'),
        700: 'rgb(58 58 60 / <alpha-value>)',
        800: 'rgb(44 44 46 / <alpha-value>)',
        900: 'rgb(28 28 30 / <alpha-value>)',
        950: 'rgb(14 14 16 / <alpha-value>)'
    };
    const neutralBorder = Object.fromEntries([50, 100, 200, 300, 400, 500, 600, 700, 800].map(shade => [shade, rgb('line')]));
    const textColor = {}, backgroundColor = { white: rgb('surface') }, borderColor = {};
    for (const color of ['slate', 'stone', 'gray', 'zinc', 'neutral']) {
        textColor[color] = neutralText;
        backgroundColor[color] = neutralSurface;
        borderColor[color] = neutralBorder;
    }
    for (const [color, token] of Object.entries({
        orange: 'warm', amber: 'amber', yellow: 'amber',
        blue: 'blue', indigo: 'blue', sky: 'blue',
        green: 'green', emerald: 'green', teal: 'green',
        purple: 'violet', violet: 'violet',
        pink: 'rose', rose: 'rose', red: 'red'
    })) {
        textColor[color] = Object.fromEntries([400, 500, 600, 700, 800, 900, 950].map(shade => [shade, rgb(`${token}-ink`)]));
        backgroundColor[color] = Object.fromEntries([50, 100, 200].map(shade => [shade, rgb(`${token}-soft`)]));
        borderColor[color] = Object.fromEntries([50, 100, 200, 300].map(shade => [shade, rgb(`${token}-line`)]));
    }
    module.exports = {
        content: ['./app/web/templates/*.html', './app/web/static/*.js'],
        safelist: ['hidden', 'flex', 'grid', 'block', 'opacity-0', 'bg-white', 'text-red-600', 'text-emerald-600'],
        theme: { extend: {
            fontFamily: { sans: ['-apple-system', 'BlinkMacSystemFont', '"SF Pro Text"', '"SF Pro Display"', 'system-ui', 'sans-serif'] },
            textColor, backgroundColor, borderColor,
            boxShadow: { sm: 'var(--shadow-small)', md: 'var(--shadow-panel)', lg: 'var(--shadow-panel)', xl: 'var(--shadow-float)', '2xl': 'var(--shadow-float)' }
        } }
    };
})();
