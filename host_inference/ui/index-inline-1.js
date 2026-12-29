        if (typeof window !== 'undefined' && window.tailwind) {
            window.tailwind.config = {
                theme: {
                    extend: {
                        colors: {
                            darkBg: '#050816',
                            panelBg: '#0c1430',
                            accentPurple: '#7c3aed',
                            accentPink: '#0d9488',
                            accentCyan: '#22d3ee',
                        },
                        fontFamily: {
                            sans: ['Plus Jakarta Sans', 'system-ui', '-apple-system', 'sans-serif'],
                            display: ['Instrument Serif', 'Georgia', 'serif'],
                            body: ['Plus Jakarta Sans', 'system-ui', '-apple-system', 'sans-serif'],
                            mono: ['JetBrains Mono', 'ui-monospace', 'monospace'],
                        }
                    }
                }
            };
        }
